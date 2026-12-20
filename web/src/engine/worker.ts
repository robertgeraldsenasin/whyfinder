/// <reference lib="webworker" />
/**
 * The engine runs here so the page stays fluid: EASE^R's inverse, pushes and counterfactual
 * re-runs never block an animation frame.
 *
 * Two models live here. The slice engine builds EASE^R and the graph live on the 1,000 most-played
 * games: Under the hood replays that build. With the served catalogue (ADR-0022), recommendations,
 * explanations and push traces come from the catalogue instead, whose rows were computed offline
 * and are fetched as needed. Every index that leaves the worker is a catalogue index; the slice's
 * games are all in the catalogue, so its indices are translated by game ID.
 */
import { AskIndex, Dense, type DenseFile, sentence, shares, withTaste } from './ask';
import { CatalogueEngine, decodeCoplay } from './catalogue';
import { Engine, type ModelRows } from './engine';
import { fetchBytes } from './fetch';
import { neighbours, type Graph } from './graph';
import { push } from './ppr';
import type { Hub, Request, Response } from './protocol';
import { hilbertOrder } from './protocol';
import type { HistoryEntry } from './types';

let core: Engine | null = null;
let askIndex: Promise<AskIndex> | null = null;
let catalogueBase: string | null = null;
let catalogueAsk = false;
let served: CatalogueEngine | null = null;
/** Slice index → served index (identity without a catalogue). */
let toServed: Int32Array = new Int32Array(0);
const post = (message: Response, transfer: Transferable[] = []) =>
  (self as unknown as DedicatedWorkerGlobalScope).postMessage(message, transfer);

function gramImage(e: Engine, order: number[]): Uint8ClampedArray {
  const n = e.n;
  let max = 0;
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) if (i !== j) max = Math.max(max, e.G[i * n + j]);
  const img = new Uint8ClampedArray(n * n);
  const scale = 255 / Math.log1p(max);
  for (let a = 0; a < n; a++) {
    for (let b = 0; b < n; b++) {
      const i = order[a];
      const j = order[b];
      img[a * n + b] = i === j ? 0 : Math.round(Math.log1p(e.G[i * n + j]) * scale);
    }
  }
  return img;
}

function hubsOf(graph: Graph, games: { x: number; y: number }[]): Hub[] {
  const hubs: Hub[] = [];
  for (let v = graph.nGames; v < graph.kinds.length; v++) {
    const { nodes } = neighbours(graph, v);
    let x = 0;
    let y = 0;
    let count = 0;
    for (const u of nodes) {
      if (u < graph.nGames) {
        x += games[u].x;
        y += games[u].y;
        count++;
      }
    }
    hubs.push({ node: v, kind: graph.kinds[v], name: graph.names[v], x: x / count, y: y / count, games: count });
  }
  return hubs;
}

const bytes = (url: string): Promise<ArrayBuffer> => fetchBytes(url);

/** The model recommendations come from. */
const model = (): ModelRows & { explain: Engine['explain'] | CatalogueEngine['explain']; weight(h: number): number } => served ?? core!;

self.onmessage = async (event: MessageEvent<Request>) => {
  const req = event.data;
  try {
    if (req.type === 'init') {
      core = new Engine(req.slice, req.model, (p) => post({ id: req.id, type: 'progress', progress: p }));
      const e = core;
      let catalogueMs: number | undefined;
      if (req.catalogue) {
        const t0 = performance.now();
        const base = req.catalogue.base;
        catalogueBase = base;
        catalogueAsk = !!req.catalogue.file.ask;
        const coplay = decodeCoplay(await bytes(`${base}graph.bin`));
        served = new CatalogueEngine(req.catalogue.file, coplay, (path) => bytes(base + path));
        const index = new Map(served.gameIds.map((id, i) => [id, i]));
        toServed = Int32Array.from(e.gameIds.map((id) => index.get(id) ?? -1));
        catalogueMs = performance.now() - t0;
      } else {
        served = null;
        toServed = Int32Array.from(e.gameIds.map((_, i) => i));
      }
      const m = model();
      const order = hilbertOrder(e.games.map((g) => [g.x, g.y]));
      const image = gramImage(e, order);
      post(
        {
          id: req.id,
          type: 'ready',
          info: {
            timings: { ...e.timings, catalogue: catalogueMs },
            served: served
              ? { games: served.n, played: served.file.build.played, new: served.file.build.new, catalogue: true }
              : { games: e.n, played: e.n, new: 0, catalogue: false },
            nodes: m.graph.kinds.length,
            edges: m.graph.indices.length / 2,
            gramOrder: order.map((i) => toServed[i]),
            gramImage: image,
            hubs: hubsOf(m.graph, m.games),
          },
        },
        [image.buffer],
      );
      return;
    }
    if (!core) throw new Error('engine not initialised');
    const e = core;
    const m = model();
    if (req.type === 'explain') {
      const history = req.history.map(([j, hours]) => [j, m.weight(hours)] as HistoryEntry);
      const result = await m.explain(history, { beta: req.beta, theta: req.theta, allowed: req.allowed ?? null });
      post({ id: req.id, type: 'explained', result });
    } else if (req.type === 'trace') {
      if (served) await served.ensure(req.seeds);
      const { restartAlpha, pushEps } = m.params;
      const traces = req.seeds.map((seed) => {
        const r = push(m.graph, seed, restartAlpha, pushEps, { trace: true });
        const top: [number, number][] = [];
        const row = m.piRow(seed);
        for (let i = 0; i < m.n; i++) if (row[i] > 0) top.push([i, row[i]]);
        top.sort((a, b) => b[1] - a[1]);
        return {
          seed,
          rounds: r.rounds,
          pushes: r.pushes,
          residualMass: r.residualMass,
          trace: (r.trace ?? []).map((t) => ({ active: t.active.length, p: t.p, settled: t.settled, residual: t.residual })),
          top: top.slice(0, 12),
          degree: m.graph.degree[seed],
        };
      });
      post({ id: req.id, type: 'traced', traces });
    } else if (req.type === 'neighbours') {
      if (served) await served.ensure(req.rows);
      // G comes from the slice, so it is known only when both games are in it.
      const toCore = new Map<number, number>();
      toServed.forEach((s, c) => toCore.set(s, c));
      const rows = req.rows.map((j) => {
        const b = m.bRow(j);
        const order = Array.from({ length: m.n }, (_, i) => i).filter((i) => i !== j && b[i] !== 0);
        order.sort((x, y) => b[y] - b[x] || x - y);
        const cj = toCore.get(j);
        const g = (i: number) => {
          const ci = toCore.get(i);
          return cj !== undefined && ci !== undefined ? e.G[cj * e.n + ci] : Number.NaN;
        };
        return { game: j, top: order.slice(0, 8).map((i) => [i, b[i], g(i)] as [number, number, number]) };
      });
      post({ id: req.id, type: 'neighbours', rows });
    } else if (req.type === 'ask') {
      // Built on first use: BM25 over every game's title, tags, genres, studios and description,
      // and the LSA space shipped with the catalogue; by words alone if that space is missing.
      askIndex ??= (async () => {
        let descriptions = m.games.map(() => '');
        let dense: Dense | null = null;
        if (catalogueBase) {
          const base = catalogueBase;
          const [docs, space] = await Promise.all([
            // Without descriptions or the LSA space the box still answers, by titles and tags.
            fetchBytes(`${base}docs.json`)
              .then((b) => JSON.parse(new TextDecoder().decode(b)) as { docs: string[] })
              .catch(() => null),
            catalogueAsk
              ? Promise.all([bytes(`${base}ask.json`).then((b) => JSON.parse(new TextDecoder().decode(b)) as DenseFile), bytes(`${base}ask.bin`)])
                  .then(([meta, bin]) => new Dense(meta, bin))
                  .catch(() => null)
              : Promise.resolve(null),
          ]);
          if (docs) descriptions = docs.docs;
          if (space && space.games === m.n) dense = space;
        }
        return new AskIndex(m.games, descriptions, dense);
      })();
      // A failed build is not kept: the next question builds again.
      const building = askIndex;
      const index = await building.catch((error: unknown) => {
        if (askIndex === building) askIndex = null;
        throw error;
      });
      const history = req.history.map(([j, hours]) => [j, m.weight(hours)] as HistoryEntry);
      if (served) await served.ensure(history.map(([j]) => j));
      const hits = index.search(req.question, 200, req.allowed ?? null);
      let scores: Float64Array | null = null;
      if (history.length) {
        scores = new Float64Array(m.n);
        for (const [j, x] of history) {
          const row = m.mRow(j);
          for (let i = 0; i < m.n; i++) if (row[i] !== 0) scores[i] += x * row[i];
        }
      }
      // An empty sky: the question is fused with popularity (plays in the training window).
      const prior = scores ?? Float64Array.from(m.games, (g) => g.plays || 0);
      const byGame = new Map(hits.map((h) => [h.game, h]));
      const ranked = withTaste(hits, prior, new Set(history.map(([j]) => j))).slice(0, req.k ?? 10);
      const picks = ranked.map(([g]) => {
        const parts = history.map(([j, x]) => [j, x * m.mRow(j)[g]] as [number, number]).sort((a, b) => b[1] - a[1]);
        const total = scores ? scores[g] : 0;
        const reasons = shares(parts.map(([j, c]) => [m.games[j].title, c]), total);
        const hit = byGame.get(g)!;
        const isNew = !!m.games[g].isNew;
        return {
          game: g,
          sentence: sentence({ title: m.games[g].title, matches: hit.matches, reasons, isNew }),
          matches: hit.matches,
          reasons: parts.filter(([, c]) => c > 0 && total > 0).map(([j, c]) => [j, c / total] as [number, number]),
          isNew,
          writtenBy: 'template' as const,
        };
      });
      const by = index.dense ? 'BM25 + LSA' : 'BM25';
      post({ id: req.id, type: 'asked', result: { question: req.question, picks, retrieval: `${by}, fused with ${scores ? 'your taste' : 'popularity'} by RRF`, where: 'browser' } });
    } else if (req.type === 'verify') {
      const result = e.verifyConstants((done, total) =>
        post({ id: req.id, type: 'progress', progress: { phase: 'pi', done, total } }),
      );
      post({ id: req.id, type: 'verified', result: { ...result, cBModel: e.cB, cPiModel: e.cPi } });
    }
  } catch (error) {
    post({ id: req.id, type: 'error', message: error instanceof Error ? error.message : String(error) });
  }
};

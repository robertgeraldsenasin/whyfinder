/**
 * The served catalogue (ADR-0022): the browser engine fed the exported rows must reproduce the
 * Python pipeline on them: graph, candidates, scores, picks, exact attributions, counterfactuals
 * and paths. The fixture and its goldens come from tests/unit/export/test_catalogue.py, which
 * fails when they go stale.
 */
import { readFileSync } from 'node:fs';
import { beforeAll, describe, expect, it } from 'vitest';
import { CatalogueEngine, type CatalogueFile, DENSE_ROWS, decodeCoplay, decodeShard, expandGames } from './catalogue';
import { confidence } from './blend';
import type { HistoryEntry } from './types';

const here = (path: string) => new URL(`./__fixtures__/catalogue/${path}`, import.meta.url);
const buffer = (path: string): ArrayBuffer => {
  const b = readFileSync(here(path));
  return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength) as ArrayBuffer;
};
const file = JSON.parse(readFileSync(here('catalogue.json'), 'utf8')) as CatalogueFile;

interface GoldenCase {
  titles: string[];
  hours: number[];
  history: HistoryEntry[];
  candidates: number[];
  candidateScores: number[];
  picks: {
    pick: number;
    score: number;
    attributions: [number, number, number, number][];
    counterfactual: { removed: number[]; runs: number };
    paths: [number | null, string, number][];
  }[];
  variety: boolean[];
}
const goldens = JSON.parse(readFileSync(here('goldens.json'), 'utf8')) as {
  graph: { nodes: number; edges: number; degree: number[]; names: string[] };
  cases: GoldenCase[];
};

function close(actual: number, expected: number, tol = 1e-9): void {
  const bound = tol * Math.max(1, Math.abs(expected));
  if (!(Math.abs(actual - expected) <= bound)) expect.fail(`expected ${expected}, got ${actual}`);
}

let engine: CatalogueEngine;
let fetched: string[];
beforeAll(() => {
  fetched = [];
  engine = new CatalogueEngine(file, decodeCoplay(buffer('graph.bin')), async (path) => {
    fetched.push(path);
    return buffer(path);
  });
});

describe('the served catalogue', () => {
  it('rebuilds the exact graph Π was computed on', () => {
    expect(engine.graph.kinds.length).toBe(goldens.graph.nodes);
    expect(engine.graph.indices.length / 2).toBe(goldens.graph.edges);
    expect(engine.graph.names.slice(engine.graph.nGames)).toEqual(goldens.graph.names);
    goldens.graph.degree.forEach((d, v) => close(engine.graph.degree[v], d));
  });

  it('expands columnar games and flags the newer ones', () => {
    const games = expandGames(file);
    expect(games.map((g) => g.id)).toEqual(file.games.id);
    expect(games.filter((g) => g.isNew).length).toBe(file.build.new);
    expect(games.every((g) => g.tags.length <= file.params.tagsPerGame)).toBe(true);
  });

  it('fetches only the shards of the games asked for, once each', async () => {
    fetched.length = 0;
    await engine.ensure([0, 1, 0]);
    await engine.ensure([1]);
    expect(fetched).toEqual(['rows/000.bin']);
  });

  it('fetches a shard again after a failed fetch, not never', async () => {
    let calls = 0;
    const flaky = new CatalogueEngine(file, decodeCoplay(buffer('graph.bin')), async (path) => {
      if (++calls === 1) throw new Error('offline');
      return buffer(path);
    });
    await expect(flaky.ensure([0])).rejects.toThrow('offline');
    await flaky.ensure([0]);
    expect(flaky.row(0).cols.length).toBeGreaterThan(0);
    expect(calls).toBe(2);
  });

  it('keeps only the most recently used dense rows, and they stay right', async () => {
    const all = Array.from({ length: file.n }, (_, j) => j);
    await engine.ensure(all);
    const first = Array.from(engine.mRow(1, 0.5));
    const kept = engine.mRow(2, 0.25);
    // A slider dragged through many β values: far more rows than are kept.
    for (let t = 0; t < DENSE_ROWS * 2; t++) {
      engine.mRow(t % file.n, 0.001 * t);
      engine.mRow(2, 0.25);
    }
    expect(engine.denseKept).toBeLessThanOrEqual(DENSE_ROWS);
    // Used all along, so still the same array; evicted long ago, so rebuilt with the same values.
    expect(engine.mRow(2, 0.25)).toBe(kept);
    expect(Array.from(engine.mRow(1, 0.5))).toEqual(first);
  });

  it('refuses a truncated shard', () => {
    expect(() => decodeShard(buffer('rows/000.bin').slice(0, 20))).toThrow(/bytes/);
  });

  for (const [k, c] of goldens.cases.entries()) {
    it(`reproduces the Python picks and their reasons: ${c.titles.join(', ')}`, async () => {
      const history = c.history.map(([j], t) => [j, confidence(c.hours[t], file.params.confidence.alpha, file.params.confidence.eps)] as HistoryEntry);
      history.forEach(([, x], t) => close(x, c.history[t][1]));
      const r = await engine.explain(history);
      expect(r.candidates).toEqual(c.candidates);
      r.candidates.forEach((i, t) => close(r.scores[i], c.candidateScores[t]));
      expect(r.picks).toEqual(c.picks.map((p) => p.pick));
      expect(r.variety).toEqual(c.variety);
      r.explanations.forEach((e, t) => {
        const want = c.picks[t];
        close(e.score, want.score);
        expect(e.attributions.map((a) => a.game)).toEqual(want.attributions.map((a) => a[0]));
        e.attributions.forEach((a, s) => {
          close(a.total, want.attributions[s][1]);
          close(a.ease, want.attributions[s][2]);
          close(a.ppr, want.attributions[s][3]);
        });
        // Exact: the contributions add up to the score.
        close(
          e.attributions.reduce((sum, a) => sum + a.total, 0),
          e.score,
        );
        expect(e.counterfactual.removed).toEqual(want.counterfactual.removed);
        expect(e.paths.map((p) => [p.via, p.kind])).toEqual(want.paths.map((p) => [p[0], p[1]]));
      });
      expect(k).toBeGreaterThanOrEqual(0);
    });
  }
});

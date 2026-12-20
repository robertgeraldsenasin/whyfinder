/**
 * The served catalogue (ADR-0022): the model built offline, its rows fetched in shards.
 *
 * The browser builds EASE^R itself only on the 1,000-game slice (ADR-0015); past about 1,500 games
 * that is too slow. The catalogue's rows of M are computed offline instead, and this engine fetches
 * only the shards holding the rows of the games in your sky. Each row keeps its raw float32 B and Π
 * values, and M is rebuilt from them as β·(b/c_B) + (1−β)·(π/c_Π), exactly as the Python export
 * does, so scores, picks and attributions match it and sum(contributions) == score stays exact.
 * Twin of src/whyfinder/export/catalogue.py.
 */
import { confidence } from './blend';
import { tfidfVectors, type SparseVector } from './dpp';
import { dppFeatures, explainWith, type Explained, type ModelRows, now, runWith, type RunOptions } from './engine';
import { buildGraphFromCoplay, type Graph } from './graph';
import type { Recommendation } from './pipeline';
import type { HistoryEntry, Params, SliceGame } from './types';

export interface CatalogueFile {
  version: number;
  source: string;
  split: { t1: string | null; method: string | null };
  users: number;
  n: number;
  params: Params;
  rowK: number;
  cB: number;
  cPi: number;
  shards: { games: number; count: number; path: string };
  /** The ask box's LSA space (ask.json, ask.bin), when the export shipped one. */
  ask?: { dim: number; terms: number };
  names: { tags: string[]; genres: string[]; studios: string[] };
  games: {
    id: number[];
    title: string[];
    developer: number[];
    publisher: number[];
    tags: number[][];
    genres: number[][];
    year: (number | null)[];
    price: (number | null)[];
    plays: number[];
    reviews: number[];
    positive: (number | null)[];
    x: number[];
    y: number[];
    new: boolean[];
    /** Where a game's header image is, when Steam's usual address will not find it (ADR-0024). */
    art?: (string | null)[];
  };
  build: Record<string, unknown> & { games: number; played: number; new: number };
}

/** One row: its columns (ascending) and the raw B and Π values there. */
export interface Row {
  cols: Uint32Array;
  b: Float64Array;
  pi: Float64Array;
}

/** The catalogue's games as the UI's game records. */
export function expandGames(c: CatalogueFile): SliceGame[] {
  const g = c.games;
  const studio = (k: number) => (k >= 0 ? c.names.studios[k] : null);
  return g.id.map((id, i) => ({
    id,
    title: g.title[i],
    developer: studio(g.developer[i]),
    publisher: studio(g.publisher[i]),
    tags: g.tags[i].map((k) => c.names.tags[k]),
    genres: g.genres[i].map((k) => c.names.genres[k]),
    year: g.year[i],
    price: g.price[i],
    plays: g.plays[i],
    x: g.x[i],
    y: g.y[i],
    reviews: g.reviews[i],
    positive: g.positive[i],
    isNew: g.new[i],
    art: g.art?.[i] ?? null,
  }));
}

function header(buf: ArrayBuffer, what: string, arrays: number): { count: number; offsets: Uint32Array; start: number; total: number } {
  const view = new DataView(buf);
  const count = buf.byteLength >= 4 ? view.getUint32(0, true) : 0;
  if (buf.byteLength < 4 + 4 * (count + 1)) throw new Error(`${what} is ${buf.byteLength} bytes, too short for ${count} rows`);
  const offsets = new Uint32Array(count + 1);
  for (let i = 0; i <= count; i++) offsets[i] = view.getUint32(4 + 4 * i, true);
  const total = offsets[count];
  const start = 4 + 4 * (count + 1);
  if (buf.byteLength !== start + 4 * arrays * total) throw new Error(`${what} is ${buf.byteLength} bytes, expected ${start + 4 * arrays * total}`);
  return { count, offsets, start, total };
}

function uint32s(buf: ArrayBuffer, offset: number, length: number): Uint32Array {
  const view = new DataView(buf);
  const out = new Uint32Array(length);
  for (let i = 0; i < length; i++) out[i] = view.getUint32(offset + 4 * i, true);
  return out;
}

function float32s(buf: ArrayBuffer, offset: number, length: number): Float64Array {
  const view = new DataView(buf);
  const out = new Float64Array(length);
  for (let i = 0; i < length; i++) out[i] = view.getFloat32(offset + 4 * i, true);
  return out;
}

/** A shard's rows (layout in catalogue.py): uint32 count, offsets, cols; float32 b, π. */
export function decodeShard(buf: ArrayBuffer): Row[] {
  const { count, offsets, start, total } = header(buf, 'shard', 3);
  const cols = uint32s(buf, start, total);
  const b = float32s(buf, start + 4 * total, total);
  const pi = float32s(buf, start + 8 * total, total);
  const rows: Row[] = [];
  for (let i = 0; i < count; i++) {
    const a = offsets[i];
    const z = offsets[i + 1];
    rows.push({ cols: cols.slice(a, z), b: b.slice(a, z), pi: pi.slice(a, z) });
  }
  return rows;
}

/** graph.bin: each game's co-play neighbours with float32 cosines. */
export function decodeCoplay(buf: ArrayBuffer): [number, number][][] {
  const { count, offsets, start, total } = header(buf, 'graph.bin', 2);
  const targets = uint32s(buf, start, total);
  const cosines = float32s(buf, start + 4 * total, total);
  const out: [number, number][][] = [];
  for (let i = 0; i < count; i++) {
    const row: [number, number][] = [];
    for (let k = offsets[i]; k < offsets[i + 1]; k++) row.push([targets[k], cosines[k]]);
    out.push(row);
  }
  return out;
}

export type Fetcher = (path: string) => Promise<ArrayBuffer>;

/** Dense rows a catalogue engine keeps (about 10 MB at 13k games). */
export const DENSE_ROWS = 96;

export class CatalogueEngine implements ModelRows {
  readonly n: number;
  readonly games: SliceGame[];
  readonly gameIds: number[];
  readonly params: Params;
  readonly cB: number;
  readonly cPi: number;
  readonly graph: Graph;
  readonly vectors: SparseVector[];
  readonly file: CatalogueFile;
  private rows = new Map<number, Row>();
  private loading = new Map<number, Promise<void>>();
  private dense = new Map<string, Float64Array>();

  constructor(
    file: CatalogueFile,
    coplay: [number, number][][],
    private fetchShard: Fetcher,
  ) {
    this.file = file;
    this.n = file.n;
    this.games = expandGames(file);
    this.gameIds = file.games.id;
    this.params = file.params;
    this.cB = file.cB;
    this.cPi = file.cPi;
    this.graph = buildGraphFromCoplay(this.games, coplay, this.params);
    this.vectors = tfidfVectors(dppFeatures(this.games));
  }

  shardOf(j: number): number {
    return Math.floor(j / this.file.shards.games);
  }

  /** Fetch the shards holding these rows (each shard once, however many ask). */
  async ensure(rows: Iterable<number>): Promise<void> {
    const wanted = new Set<number>();
    for (const j of rows) if (!this.rows.has(j)) wanted.add(this.shardOf(j));
    await Promise.all(
      [...wanted].map((s) => {
        let p = this.loading.get(s);
        if (!p) {
          const name = this.file.shards.path.replace('{shard}', String(s).padStart(3, '0'));
          p = this.fetchShard(name).then((buf) => {
            decodeShard(buf).forEach((row, k) => this.rows.set(s * this.file.shards.games + k, row));
          });
          p.catch(() => this.loading.delete(s));
          this.loading.set(s, p);
        }
        return p;
      }),
    );
  }

  row(j: number): Row {
    const r = this.rows.get(j);
    if (!r) throw new Error(`row ${j} not loaded`);
    return r;
  }

  /** A row spread out over every game, kept for the next run: the most recently used
   * DENSE_ROWS of them (each is 8 bytes a game, about 105 KB at 13k games), so moving the β
   * slider back and forth does not fill the tab's memory. */
  private denseOf(key: string, j: number, fill: (r: Row, out: Float64Array) => void): Float64Array {
    let out = this.dense.get(key);
    if (out) {
      this.dense.delete(key);
    } else {
      out = new Float64Array(this.n);
      fill(this.row(j), out);
      while (this.dense.size >= DENSE_ROWS) this.dense.delete(this.dense.keys().next().value!);
    }
    this.dense.set(key, out);
    return out;
  }

  /** How many dense rows are kept now (for tests). */
  get denseKept(): number {
    return this.dense.size;
  }

  bRow(j: number): Float64Array {
    return this.denseOf(`b:${j}`, j, (r, out) => r.cols.forEach((c, k) => (out[c] = r.b[k])));
  }

  piRow(j: number): Float64Array {
    return this.denseOf(`pi:${j}`, j, (r, out) => r.cols.forEach((c, k) => (out[c] = r.pi[k])));
  }

  /** Row j of the served M: the stored entries blended at β (the export's β gives exactly the
   * Python row; another β reweighs the same entries). */
  mRow(j: number, beta = this.params.beta): Float64Array {
    return this.denseOf(`m:${j}:${beta}`, j, (r, out) =>
      r.cols.forEach((c, k) => {
        if (c !== j) out[c] = beta * (r.b[k] / this.cB) + (1 - beta) * (r.pi[k] / this.cPi);
      }),
    );
  }

  weight(hours: number): number {
    return confidence(hours, this.params.confidence.alpha, this.params.confidence.eps);
  }

  async run(history: HistoryEntry[], opts: RunOptions = {}): Promise<Recommendation> {
    await this.ensure(history.map(([j]) => j));
    return runWith(this, history, opts);
  }

  async explain(history: HistoryEntry[], opts: RunOptions = {}): Promise<Explained> {
    const t0 = now();
    await this.ensure(history.map(([j]) => j));
    return explainWith(this, history, opts, now() - t0);
  }
}

/**
 * The ask box in the browser (ADR-0023): BM25 (by words) and LSA (by meaning) over the catalogue's
 * games, fused by reciprocal rank fusion, then fused with your taste, and one grounded sentence per
 * pick. Twins of tokenize (rag/text.py), BM25 (rag/bm25.py), the game documents, the shipped LSA
 * space, search and with_taste (rag/games.py) and the template (rag/answer.py). The API only adds,
 * optionally, a model's rewording under the same checks.
 */
import type { SliceGame } from './types';

// prettier-ignore
const STOP = new Set(["a","about","above","after","again","against","all","am","an","and","any","are","aren't","as","at","be","because","been","before","being","below","between","both","but","by","can","can't","cannot","could","couldn't","did","didn't","do","does","doesn't","doing","don't","down","during","each","few","for","from","further","had","hadn't","has","hasn't","have","haven't","having","he","he'd","he'll","he's","her","here","here's","hers","herself","him","himself","his","how","how's","i","i'd","i'll","i'm","i've","if","in","into","is","isn't","it","it's","its","itself","let's","me","more","most","mustn't","my","myself","no","nor","not","of","off","on","once","only","or","other","ought","our","ours","ourselves","out","over","own","same","shan't","she","she'd","she'll","she's","should","shouldn't","so","some","such","than","that","that's","the","their","theirs","them","themselves","then","there","there's","these","they","they'd","they'll","they're","they've","this","those","through","to","too","under","until","up","very","was","wasn't","we","we'd","we'll","we're","we've","were","weren't","what","what's","when","when's","where","where's","which","while","who","who's","whom","why","why's","with","won't","would","wouldn't","you","you'd","you'll","you're","you've","your","yours","yourself","yourselves","just","also","get","got","really","much","even","still","like","will"]);
const WORD = /[a-z0-9]+(?:'[a-z]+)?/g;

/** Lowercase, accents dropped, curly apostrophes straight; words without stop words or 1-letter
 * ones; hyphens joined first, as game vocabulary wants ("Co-op" is "coop"); without "game" and
 * "games", which every document is full of. Twin of rag/games.words. */
export function tokenize(text: string): string[] {
  const folded = text
    .replace(/-/g, '')
    .replace(/[\u2018\u2019]/g, "'")
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
  return (folded.match(WORD) ?? []).filter((w) => w.length > 1 && !STOP.has(w) && w !== 'game' && w !== 'games');
}

export const FIELDS = ['title', 'tags', 'genres', 'studios', 'description'] as const;
export type Field = (typeof FIELDS)[number];

export function fieldTokens(g: SliceGame, description: string): Record<Field, string[]> {
  return {
    title: tokenize(g.title),
    tags: tokenize(g.tags.join(' ')),
    genres: tokenize(g.genres.join(' ')),
    studios: tokenize([g.developer, g.publisher].filter(Boolean).join(' ')),
    description: tokenize(description),
  };
}

/** Title and tags twice, the rest once. */
export function documentOf(f: Record<Field, string[]>): string[] {
  return [...f.title, ...f.title, ...f.tags, ...f.tags, ...f.genres, ...f.studios, ...f.description];
}

export interface Match {
  term: string;
  fields: Field[];
}

export interface AskHit {
  game: number;
  score: number;
  matches: Match[];
  /** 1-based rank on each side of the hybrid search; null where that side did not retrieve it. */
  sparseRank?: number | null;
  denseRank?: number | null;
}

/** ask.json, written with the catalogue (rag/games.encode_dense). */
export interface DenseFile {
  dim: number;
  games: number;
  terms: string[];
  idf: number[];
  scales: number[];
}

/** The shipped LSA space: int8 term directions with a scale per term, int8 game vectors (×1/127). */
export class Dense {
  readonly dim: number;
  readonly games: number;
  private vocabulary = new Map<string, number>();
  private idf: Float64Array;
  private components: Float64Array;
  private unit: Float64Array;

  constructor(meta: DenseFile, payload: ArrayBuffer | Uint8Array) {
    const bytes = payload instanceof Uint8Array ? payload : new Uint8Array(payload);
    const { dim, games, terms } = meta;
    const expected = dim * (terms.length + games);
    if (bytes.byteLength !== expected) throw new Error(`ask.bin is ${bytes.byteLength} bytes, expected ${expected}`);
    if (meta.idf.length !== terms.length || meta.scales.length !== terms.length) throw new Error('ask.json lists one idf and one scale per term');
    const ints = new Int8Array(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    this.dim = dim;
    this.games = games;
    this.idf = Float64Array.from(meta.idf, (x) => Math.fround(x));
    this.components = new Float64Array(terms.length * dim);
    terms.forEach((t, i) => {
      this.vocabulary.set(t, i);
      const scale = Math.fround(meta.scales[i]);
      for (let c = 0; c < dim; c++) this.components[i * dim + c] = ints[i * dim + c] * scale;
    });
    this.unit = new Float64Array(games * dim);
    const offset = terms.length * dim;
    for (let i = 0; i < games * dim; i++) this.unit[i] = ints[offset + i] / 127;
  }

  /** tf-idf (1 + ln count)·idf, projected onto the space, unit length (zeros for unknown words). */
  embed(tokens: string[]): Float64Array {
    const counts = new Map<number, number>();
    for (const w of tokens) {
      const t = this.vocabulary.get(w);
      if (t !== undefined) counts.set(t, (counts.get(t) ?? 0) + 1);
    }
    const out = new Float64Array(this.dim);
    for (const t of [...counts.keys()].sort((a, b) => a - b)) {
      const w = (1 + Math.log(counts.get(t)!)) * this.idf[t];
      for (let c = 0; c < this.dim; c++) out[c] += w * this.components[t * this.dim + c];
    }
    let norm = 0;
    for (const x of out) norm += x * x;
    norm = Math.sqrt(norm);
    if (norm > 0) for (let c = 0; c < this.dim; c++) out[c] /= norm;
    return out;
  }

  /** The cosine of each game with a unit question vector. */
  cosines(q: Float64Array): Float64Array {
    const out = new Float64Array(this.games);
    for (let g = 0; g < this.games; g++) {
      let s = 0;
      for (let c = 0; c < this.dim; c++) s += this.unit[g * this.dim + c] * q[c];
      out[g] = s;
    }
    return out;
  }
}

/** BM25 with the Lucene idf, k1 = 1.2, b = 0.75 (rag/bm25.py). */
export class Bm25 {
  private postings = new Map<string, [number, number][]>();
  private idf = new Map<string, number>();
  private lengths: Float64Array;
  private avgdl: number;

  constructor(
    docs: string[][],
    private k1 = 1.2,
    private b = 0.75,
  ) {
    docs.forEach((doc, d) => {
      const counts = new Map<string, number>();
      for (const t of doc) counts.set(t, (counts.get(t) ?? 0) + 1);
      for (const [t, c] of counts) {
        let list = this.postings.get(t);
        if (!list) this.postings.set(t, (list = []));
        list.push([d, c]);
      }
    });
    const n = docs.length;
    for (const [t, list] of this.postings) this.idf.set(t, Math.log1p((n - list.length + 0.5) / (list.length + 0.5)));
    this.lengths = Float64Array.from(docs, (d) => d.length);
    this.avgdl = n ? this.lengths.reduce((a, x) => a + x, 0) / n || 1 : 1;
  }

  scores(query: string[]): Float64Array {
    const out = new Float64Array(this.lengths.length);
    const counts = new Map<string, number>();
    for (const t of query) counts.set(t, (counts.get(t) ?? 0) + 1);
    for (const [t, count] of counts) {
      const list = this.postings.get(t);
      if (!list) continue;
      const idf = this.idf.get(t)!;
      for (const [d, tf] of list) {
        const norm = this.k1 * (1 - this.b + (this.b * this.lengths[d]) / this.avgdl);
        out[d] += (count * idf * tf * (this.k1 + 1)) / (tf + norm);
      }
    }
    return out;
  }
}

export class AskIndex {
  readonly bm25: Bm25;
  private fields: Record<Field, Set<string>>[];

  constructor(
    games: SliceGame[],
    descriptions: string[],
    readonly dense: Dense | null = null,
  ) {
    if (games.length !== descriptions.length) throw new Error('one description per game');
    if (dense && dense.games !== games.length) throw new Error('one LSA vector per game');
    const per = games.map((g, i) => fieldTokens(g, descriptions[i]));
    this.bm25 = new Bm25(per.map(documentOf));
    this.fields = per.map((f) => Object.fromEntries(FIELDS.map((k) => [k, new Set(f[k])])) as Record<Field, Set<string>>);
  }

  matches(game: number, words: string[]): Match[] {
    const out: Match[] = [];
    for (const term of new Set(words)) {
      const fields = FIELDS.filter((f) => this.fields[game][f].has(term));
      if (fields.length) out.push({ term, fields });
    }
    return out;
  }

  /** The k best games by words (positive BM25 only, ties by index), allowed ones only. */
  keyword(question: string, k = 200, allowed: boolean[] | null = null): AskHit[] {
    const words = tokenize(question);
    if (!words.length) return [];
    const s = this.bm25.scores(words);
    const docs: number[] = [];
    s.forEach((v, d) => {
      if (v > 0 && (!allowed || allowed[d])) docs.push(d);
    });
    docs.sort((a, b) => s[b] - s[a] || a - b);
    return docs.slice(0, k).map((d) => ({ game: d, score: s[d], matches: this.matches(d, words) }));
  }

  /** The k best games, BM25 and LSA fused by RRF (rag/games.GameIndex.search); by words alone when
   * no LSA space was shipped. On the LSA side only games at least `minCosine` close count. */
  search(question: string, k = 200, allowed: boolean[] | null = null, rrfK = 60, minCosine = 0.2): AskHit[] {
    if (!this.dense) return this.keyword(question, k, allowed);
    const words = tokenize(question);
    if (!words.length) return [];
    const sparse = this.keyword(question, k, allowed).map((h) => h.game);
    const q = this.dense.embed(words);
    const dense: number[] = [];
    if (q.some((x) => x !== 0)) {
      const cos = this.dense.cosines(q);
      cos.forEach((v, d) => {
        if (v >= minCosine && (!allowed || allowed[d])) dense.push(d);
      });
      dense.sort((a, b) => cos[b] - cos[a] || a - b);
      dense.splice(k);
    }
    const sRank = new Map(sparse.map((d, r) => [d, r + 1]));
    const dRank = new Map(dense.map((d, r) => [d, r + 1]));
    return rrf([sparse, dense], rrfK)
      .slice(0, k)
      .map(([d, score]) => ({ game: d, score, matches: this.matches(d, words), sparseRank: sRank.get(d) ?? null, denseRank: dRank.get(d) ?? null }));
  }
}

/** score(d) = Σ 1/(k + rank), best first, ties by index (rag/fuse.py). */
export function rrf(rankings: number[][], k = 60): [number, number][] {
  const scores = new Map<number, number>();
  for (const ranking of rankings) {
    const seen = new Set<number>();
    ranking.forEach((d, r) => {
      if (seen.has(d)) return;
      seen.add(d);
      scores.set(d, (scores.get(d) ?? 0) + 1 / (k + r + 1));
    });
  }
  return [...scores.entries()].sort((a, b) => b[1] - a[1] || a[0] - b[0]);
}

/** Retrieved games, owned removed, re-ranked by RRF with the model's ranking by score. */
export function withTaste(hits: AskHit[], scores: Float64Array | null, owned: Set<number>, k = 60, depth = 200): [number, number][] {
  const retrieved = hits.map((h) => h.game).filter((g) => !owned.has(g));
  if (!scores || !scores.some((v) => v > 0)) return hits.filter((h) => !owned.has(h.game)).map((h) => [h.game, h.score]);
  const taste = retrieved.filter((g) => scores[g] > 0).sort((a, b) => scores[b] - scores[a] || a - b).slice(0, depth);
  const allowed = new Set(retrieved);
  return rrf([retrieved, taste], k).filter(([d]) => allowed.has(d));
}

/** Positive contributions as whole percentages of the score, largest first, at most two. */
export function shares(contributions: [string, number][], score: number): [string, number][] {
  if (!(score > 0)) return [];
  return contributions
    .filter(([, c]) => c > 0)
    .map(([t, c]) => [t, roundHalfEven((100 * c) / score)] as [string, number])
    .filter(([, p]) => p >= 1)
    .slice(0, 2);
}

/** Python's round(): halves go to the even neighbour. */
function roundHalfEven(x: number): number {
  const r = Math.round(x);
  return Math.abs(x % 1) === 0.5 && r % 2 !== 0 ? r - 1 : r;
}

const FIELD_NAMES: Record<Field, string> = { title: 'title', tags: 'tags', genres: 'genres', studios: 'studio', description: 'description' };

function join(items: string[]): string {
  return items.length <= 1 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items.at(-1)}`;
}

export interface PickFacts {
  title: string;
  matches: Match[];
  reasons: [string, number][];
  isNew: boolean;
}

/** The grounded sentence (rag/answer.py template). */
export function sentence(f: PickFacts): string {
  const m = f.matches.slice(0, 4);
  const first = m.length
    ? `${f.title} matches ${join(m.map((x) => `“${x.term}”`))} in its ${join(FIELDS.filter((x) => m.some((y) => y.fields.includes(x))).map((x) => FIELD_NAMES[x]))}`
    : `${f.title} is close in meaning to what you asked for`;
  if (f.reasons.length) return `${first}, and ${join(f.reasons.map(([t, p]) => `${p}% of its score comes from ${t}`))}.`;
  if (f.isNew) return `${first}; it is newer than the play data, so it reached you through its tags and studios.`;
  return `${first}.`;
}

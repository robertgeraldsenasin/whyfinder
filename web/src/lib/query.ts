/**
 * Natural-language queries and filters (FR-18, FR-23), deterministic and small on purpose: the demo
 * explains what it understood and what it did not, instead of guessing.
 *
 * A query is a list of clauses separated by commas, semicolons or " and ":
 *
 * | Clause | Becomes |
 * | --- | --- |
 * | `like Hades`, `similar to Portal 2`, a bare game title | an anchor: that game joins your sky |
 * | `co-op`, `horror`, `open world` (any of the slice's tags) | a tag every pick must have |
 * | `under $20`, `below 15`, `free` | a price ceiling (free is 0) |
 * | `after 2012`, `since 2012`, `before 2010`, `2010 to 2014`, `2010s` | a release-year range |
 *
 * Anything else is reported back as not understood. Filters remove games before the shortlist, so
 * a filtered pick can never break one (the pipeline's `allowed` mask), and a game with an unknown
 * price or year fails any filter on it.
 */
import type { SliceGame } from '../engine/types';
import { titleIndex } from './search';

export interface Filters {
  tags: string[];
  maxPrice: number | null;
  yearMin: number | null;
  yearMax: number | null;
}

export const NO_FILTERS: Filters = { tags: [], maxPrice: null, yearMin: null, yearMax: null };

export interface ParsedQuery {
  anchors: number[];
  filters: Filters;
  unresolved: string[];
}

/** Lower case, letters and digits only: "Co-op" and "co op" both become "coop". */
export const fold = (text: string): string =>
  text
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]+/g, '');

const SYNONYMS: Record<string, string> = {
  coop: 'Co-op',
  cooperative: 'Co-op',
  singleplayer: 'Singleplayer',
  solo: 'Singleplayer',
  multiplayer: 'Multiplayer',
  scifi: 'Sci-fi',
  sciencefiction: 'Sci-fi',
  roguelite: 'Rogue-lite',
  roguelike: 'Rogue-like',
  shooter: 'Shooter',
  fps: 'FPS',
  rpg: 'RPG',
};

export function hasFilters(f: Filters): boolean {
  return f.tags.length > 0 || f.maxPrice !== null || f.yearMin !== null || f.yearMax !== null;
}

/** Does a game pass every filter? Unknown price or year fails a filter on it. */
export function passes(game: SliceGame, f: Filters): boolean {
  if (f.maxPrice !== null && (game.price === null || game.price > f.maxPrice)) return false;
  if ((f.yearMin !== null || f.yearMax !== null) && game.year === null) return false;
  if (f.yearMin !== null && game.year !== null && game.year < f.yearMin) return false;
  if (f.yearMax !== null && game.year !== null && game.year > f.yearMax) return false;
  if (f.tags.length) {
    const own = new Set(game.tags);
    for (const t of f.tags) if (!own.has(t)) return false;
  }
  return true;
}

/** The pipeline's mask, or null when nothing is filtered (every game allowed). */
export function allowedMask(games: SliceGame[], f: Filters): boolean[] | null {
  return hasFilters(f) ? games.map((g) => passes(g, f)) : null;
}

/** Filters in plain words, one per chip. */
export function describe(f: Filters): string[] {
  const out = f.tags.map((t) => t);
  if (f.maxPrice !== null) out.push(f.maxPrice === 0 ? 'Free' : `Under $${f.maxPrice % 1 ? f.maxPrice.toFixed(2) : f.maxPrice}`);
  if (f.yearMin !== null && f.yearMax !== null) out.push(f.yearMin === f.yearMax ? `${f.yearMin}` : `${f.yearMin} to ${f.yearMax}`);
  else if (f.yearMin !== null) out.push(`${f.yearMin} or later`);
  else if (f.yearMax !== null) out.push(`${f.yearMax} or earlier`);
  return out;
}

/** The game a phrase names (lib/search.ts): the same words first, then the title's start, its words
 * in any order or its initials, ties to the most played. */
export function findGame(phrase: string, games: SliceGame[]): number | null {
  return titleIndex(games).find(phrase);
}

function tagFor(phrase: string, vocabulary: Map<string, string>): string | null {
  const key = fold(phrase);
  return vocabulary.get(key) ?? (SYNONYMS[key] && vocabulary.has(fold(SYNONYMS[key])) ? SYNONYMS[key] : null);
}

const PRICE = /^(?:under|below|less than|cheaper than|max|up to|<)\s*\$?\s*(\d+(?:\.\d+)?)\s*(?:dollars|usd)?$/;
const AFTER = /^(after|since|from)\s+((?:19|20)\d\d)$/;
const BEFORE = /^(before|until|up to|through)\s+((?:19|20)\d\d)$/;
const RANGE = /^(?:from\s+)?((?:19|20)\d\d)\s*(?:-|to|–|—)\s*((?:19|20)\d\d)$/;
const DECADE = /^((?:19|20)\d)0s$/;
const LIKE = /^(?:games?\s+)?(?:like|similar to)\s+(.+)$/;

/** Is `phrase` exactly a title (after an optional "like"), so separators inside it must not split it? */
function isTitle(phrase: string, games: SliceGame[]): boolean {
  const c = phrase.trim().toLowerCase();
  const m = c.match(LIKE);
  return titleIndex(games).exact(m ? m[1] : c) !== null;
}

/** Split on commas, semicolons, "and" and "with", but keep titles like "Papers, Please" whole. */
export function clauses(text: string, games: SliceGame[]): string[] {
  const parts = text.split(/(,|;|\band\b|\bwith\b)/i);
  const out: string[] = [];
  let i = 0;
  while (i < parts.length) {
    let taken = false;
    for (let j = Math.min(parts.length - 1, i + 4); j > i; j -= 2) {
      const joined = parts.slice(i, j + 1).join('');
      if (isTitle(joined, games)) {
        out.push(joined.trim());
        i = j + 2;
        taken = true;
        break;
      }
    }
    if (!taken) {
      if (parts[i].trim()) out.push(parts[i].trim());
      i += 2;
    }
  }
  return out;
}

/** What one clause can say: a game to start from, a tag, a price cap or a span of years. */
type Piece =
  | { kind: 'anchor'; index: number }
  | { kind: 'tag'; tag: string }
  | { kind: 'price'; max: number }
  | { kind: 'years'; min: number | null; max: number | null };

/** Words a description can carry between its pieces without meaning anything to the parser. */
const FILLER = new Set(['or', 'but', 'plus', 'also', 'games', 'game', 'something', 'anything', 'some']);
/** The longest piece tried inside a clause, in words ("like" and a long title). */
const MAX_PIECE_WORDS = 10;

/** What a whole clause (lower case, single spaces) says, or null. */
function readClause(c: string, games: SliceGame[], vocabulary: Map<string, string>): Piece | null {
  let m: RegExpMatchArray | null;
  if ((m = c.match(LIKE))) {
    const i = findGame(m[1], games);
    return i === null ? null : { kind: 'anchor', index: i };
  }
  if (c === 'free' || c === 'free to play' || c === 'f2p') return { kind: 'price', max: 0 };
  if ((m = c.match(PRICE))) return { kind: 'price', max: Number(m[1]) };
  if ((m = c.match(AFTER))) return { kind: 'years', min: Number(m[2]) + (m[1] === 'after' ? 1 : 0), max: null };
  if ((m = c.match(BEFORE))) return { kind: 'years', min: null, max: Number(m[2]) - (m[1] === 'before' ? 1 : 0) };
  if ((m = c.match(RANGE))) {
    return { kind: 'years', min: Math.min(Number(m[1]), Number(m[2])), max: Math.max(Number(m[1]), Number(m[2])) };
  }
  if ((m = c.match(DECADE))) return { kind: 'years', min: Number(`${m[1]}0`), max: Number(`${m[1]}0`) + 9 };
  if (/^(?:19|20)\d\d$/.test(c)) return { kind: 'years', min: Number(c), max: Number(c) };
  const tag = tagFor(c, vocabulary);
  if (tag) return { kind: 'tag', tag };
  const i = titleIndex(games).exact(c);
  return i === null ? null : { kind: 'anchor', index: i };
}

/**
 * A clause that says nothing as a whole, read as a run of pieces that each do: "like portal 2
 * under $20", "co-op like portal 2 after 2015", "portal 2 co-op", "like portal 2 or terraria".
 * Filler words may sit between pieces; any other word left over and the clause stays unresolved.
 * The reading with the fewest pieces wins, then the one with the fewest words inside its games
 * (so "or" is not swallowed into a title), then the longest first piece. A reading made only of
 * tags ("roguelike horror") stays as words, for the ask box to weigh rather than require; commas
 * ("roguelike, horror") still make them filters.
 */
function readPieces(c: string, read: (piece: string) => Piece | null): Piece[] | null {
  const words = c.split(' ').filter(Boolean);
  const n = words.length;
  if (n < 2) return null;
  type Best = { pieces: number; gameWords: number; take: number; piece: Piece | null };
  const best: (Best | null)[] = new Array(n + 1).fill(null);
  best[n] = { pieces: 0, gameWords: 0, take: 0, piece: null };
  for (let i = n - 1; i >= 0; i--) {
    let here: Best | null = null;
    const next = best[i + 1];
    if (FILLER.has(words[i]) && next) here = { pieces: next.pieces, gameWords: next.gameWords, take: 1, piece: null };
    for (let len = Math.min(MAX_PIECE_WORDS, n - i); len >= 1; len--) {
      const rest = best[i + len];
      if (!rest) continue;
      const piece = read(words.slice(i, i + len).join(' '));
      if (!piece) continue;
      const pieces = rest.pieces + 1;
      const gameWords = rest.gameWords + (piece.kind === 'anchor' ? len : 0);
      if (!here || pieces < here.pieces || (pieces === here.pieces && gameWords < here.gameWords)) {
        here = { pieces, gameWords, take: len, piece };
      }
    }
    best[i] = here;
  }
  if (!best[0] || best[0].pieces === 0) return null;
  const out: Piece[] = [];
  for (let i = 0; i < n; ) {
    const b = best[i]!;
    if (b.piece) out.push(b.piece);
    i += b.take;
  }
  return out.every((p) => p.kind === 'tag') ? null : out;
}

export function parseQuery(text: string, games: SliceGame[]): ParsedQuery {
  const vocabulary = new Map<string, string>();
  for (const g of games) for (const t of g.tags) vocabulary.set(fold(t), t);
  const anchors: number[] = [];
  const tags: string[] = [];
  const unresolved: string[] = [];
  const f: Filters = { ...NO_FILTERS, tags };
  const seen = new Map<string, Piece | null>();
  const read = (piece: string): Piece | null => {
    if (!seen.has(piece)) seen.set(piece, readClause(piece, games, vocabulary));
    return seen.get(piece)!;
  };
  for (const raw of clauses(text, games)) {
    const c = raw.toLowerCase().replace(/\s+/g, ' ');
    const whole = read(c);
    const pieces = whole ? [whole] : readPieces(c, read);
    if (!pieces) {
      unresolved.push(raw);
      continue;
    }
    for (const p of pieces) {
      if (p.kind === 'anchor') {
        if (!anchors.includes(p.index)) anchors.push(p.index);
      } else if (p.kind === 'tag') {
        if (!tags.includes(p.tag)) tags.push(p.tag);
      } else if (p.kind === 'price') {
        f.maxPrice = p.max;
      } else {
        if (p.min !== null) f.yearMin = p.min;
        if (p.max !== null) f.yearMax = p.max;
      }
    }
  }
  return { anchors, filters: f, unresolved };
}

/** Merge new filters into old ones (new values win, tags accumulate). */
export function merge(a: Filters, b: Filters): Filters {
  return {
    tags: [...a.tags, ...b.tags.filter((t) => !a.tags.includes(t))],
    maxPrice: b.maxPrice ?? a.maxPrice,
    yearMin: b.yearMin ?? a.yearMin,
    yearMax: b.yearMax ?? a.yearMax,
  };
}

/**
 * Finding a game by what people type (#122). Titles and queries are read the same way: case,
 * accents, trademark signs and apostrophes go ("Baldur's" is "baldurs"), other punctuation splits
 * words ("Counter-Strike", "NieR:Automata"), and roman numerals up to XX read as numbers ("DARK SOULS
 * III" is "dark souls 3"). Then, best first:
 *
 * 0. the same words: "dark souls 3"
 * 1. the title starts with the query: "elden" for ELDEN RING
 * 2. every word of the query starts a word of the title, in any order: "civ 6", "wild witcher"
 * 3. the query is the title's initials: "gta v", "gtav", "rdr2", "bg3", "l4d2"
 * 4. as 2, with one typo in a word of four letters or more: "stardwe valley", "hollow knigth"
 *
 * Tiers 1 to 3 are equally good answers, so among them the more played game wins: "cs" is
 * Counter-Strike before CS2D, "cod" Call of Duty before CODE VEIN. Ties go to the more played game,
 * then the shorter title, then the lower index, so a search is deterministic.
 */
import type { SliceGame } from '../engine/types';

// A Map, not an object: a title word like "constructor" must not find Object's prototype.
const ROMAN = new Map(
  ['i', 'ii', 'iii', 'iv', 'v', 'vi', 'vii', 'viii', 'ix', 'x', 'xi', 'xii', 'xiii', 'xiv', 'xv', 'xvi', 'xvii', 'xviii', 'xix', 'xx'].map((r, k) => [r, String(k + 1)]),
);

/** The words of a title or a query before numerals are read. */
function plainWords(text: string): string[] {
  return text
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[™®©]/g, '')
    .replace(/['’`]/g, '')
    .split(/[^a-z0-9]+/)
    .filter(Boolean);
}

/** The words of a title or a query, as both are compared. */
export function titleWords(text: string): string[] {
  return plainWords(text).map((w) => ROMAN.get(w) ?? w);
}

/** Two characters typed at least: "x" alone is not a search, though it reads as 10. */
const longEnough = (text: string): boolean => plainWords(text).join('').length >= 2;

/** First letters of the words, digits whole: "Red Dead Redemption 2" is "rdr2". */
function initials(words: string[]): string {
  return words.map((w) => (/^\d+$/.test(w) ? w : w[0])).join('');
}

/** At most one edit (insert, delete, substitute or swap two neighbours) between a and b? */
export function withinOne(a: string, b: string): boolean {
  if (a === b) return true;
  const la = a.length;
  const lb = b.length;
  if (Math.abs(la - lb) > 1) return false;
  let i = 0;
  while (i < la && i < lb && a[i] === b[i]) i++;
  if (la === lb) {
    if (a.slice(i + 1) === b.slice(i + 1)) return true;
    return a[i] === b[i + 1] && a[i + 1] === b[i] && a.slice(i + 2) === b.slice(i + 2);
  }
  return la > lb ? a.slice(i + 1) === b.slice(i) : a.slice(i) === b.slice(i + 1);
}

interface Entry {
  words: string[];
  joined: string;
  initials: string[];
}

export class TitleIndex {
  private entries: Entry[];
  /** A title's words → its most played game (the first on a tie), for exact lookups. */
  private byWords = new Map<string, number>();

  constructor(private games: SliceGame[]) {
    this.entries = games.map((g) => {
      const plain = plainWords(g.title);
      const words = plain.map((w) => ROMAN.get(w) ?? w);
      // "Grand Theft Auto V" answers to "gta5" and "gtav"; "The Elder Scrolls V" to "esv" as well.
      const forms = new Set<string>();
      for (const ws of [words, plain]) {
        forms.add(initials(ws));
        if (ws[0] === 'the' && ws.length > 1) forms.add(initials(ws.slice(1)));
      }
      return { words, joined: words.join(' '), initials: [...forms] };
    });
    this.entries.forEach((e, i) => {
      const held = this.byWords.get(e.joined);
      if (held === undefined || (games[i].plays || 0) > (games[held].plays || 0)) this.byWords.set(e.joined, i);
    });
  }

  /** How well a title answers a query: 0 (best) to 4, or null. */
  tier(i: number, query: string[]): number | null {
    if (!query.length) return null;
    const e = this.entries[i];
    const q = query.join(' ');
    if (e.joined === q) return 0;
    if (e.joined.startsWith(q)) return 1;
    const used = new Set<number>();
    const each = (fits: (w: string, word: string) => boolean) => {
      used.clear();
      return query.every((w) => {
        const k = e.words.findIndex((word, j) => !used.has(j) && fits(w, word));
        if (k < 0) return false;
        used.add(k);
        return true;
      });
    };
    if (each((w, word) => word.startsWith(w))) return 2;
    const squashed = query.join('');
    if (squashed.length >= 2 && e.initials.some((x) => x.startsWith(squashed) && (squashed.length >= 3 || x.length === squashed.length))) return 3;
    if (
      query.some((w) => w.length >= 4) &&
      each((w, word) => word.startsWith(w) || (w.length >= 4 && (withinOne(w, word) || withinOne(w, word.slice(0, w.length)))))
    )
      return 4;
    return null;
  }

  /** The best `limit` games for a query, skipping `skip`. */
  search(text: string, limit = 6, skip: Set<number> = new Set()): number[] {
    const query = titleWords(text);
    if (!longEnough(text)) return [];
    const hits: [number, number][] = [];
    for (let i = 0; i < this.games.length; i++) {
      if (skip.has(i)) continue;
      const t = this.tier(i, query);
      if (t !== null) hits.push([i, t]);
    }
    const g = this.games;
    const weight = (i: number) => g[i].plays || (g[i].reviews ?? 0) / 20;
    const band = (t: number) => (t === 0 ? 0 : t <= 3 ? 1 : 2);
    hits.sort((a, b) => band(a[1]) - band(b[1]) || weight(b[0]) - weight(a[0]) || g[a[0]].title.length - g[b[0]].title.length || a[0] - b[0]);
    return hits.slice(0, limit).map(([i]) => i);
  }

  /** The game a phrase names, if it names one well (tiers 0 to 3), else null. */
  find(text: string): number | null {
    const query = titleWords(text);
    if (!longEnough(text)) return null;
    const [best] = this.search(text, 1);
    return best !== undefined && (this.tier(best, query) ?? 9) <= 3 ? best : null;
  }

  /** Is the phrase exactly a title, by its words? */
  exact(text: string): number | null {
    if (!longEnough(text)) return null;
    return this.byWords.get(titleWords(text).join(' ')) ?? null;
  }
}

const cache = new WeakMap<SliceGame[], TitleIndex>();
/** One index per list of games. */
export function titleIndex(games: SliceGame[]): TitleIndex {
  let index = cache.get(games);
  if (!index) cache.set(games, (index = new TitleIndex(games)));
  return index;
}

import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import type { SliceGame } from '../engine/types';
import { titleIndex, TitleIndex, titleWords, withinOne } from './search';

const titles = [
  'DARK SOULS™ III',
  'Grand Theft Auto V Legacy',
  'Counter-Strike 2',
  'Counter-Strike',
  "Baldur's Gate 3",
  'Half-Life 2',
  "Sid Meier's Civilization® VI",
  'Hades II',
  'NieR:Automata™',
  'Red Dead Redemption 2',
  'Left 4 Dead 2',
  'Stardew Valley',
  'Hollow Knight',
  'The Witcher 3: Wild Hunt',
  'The Elder Scrolls V: Skyrim Special Edition',
  'Cities: Skylines',
  'Rust',
  'Dust: An Elysian Tail',
  'Pokémon Fan Game',
];
const games = titles.map((title, i) => ({ id: 1000 + i, title, plays: 1000 - i * 10, tags: [], genres: [], year: 2020, price: 0 }) as unknown as SliceGame);
const index = new TitleIndex(games);
const top = (q: string) => games[index.search(q, 1)[0]]?.title;

describe('reading titles', () => {
  it('drops case, accents, trademark signs and apostrophes, splits on punctuation, reads roman numerals', () => {
    expect(titleWords('DARK SOULS™ III')).toEqual(['dark', 'souls', '3']);
    expect(titleWords("Baldur's Gate 3")).toEqual(['baldurs', 'gate', '3']);
    expect(titleWords('NieR:Automata™')).toEqual(['nier', 'automata']);
    expect(titleWords('Pokémon')).toEqual(['pokemon']);
    // Only whole words up to XX are numerals: "civ" and "mix" stay words.
    expect(titleWords('Civ Mix XX XXI')).toEqual(['civ', 'mix', '20', 'xxi']);
    // Words that name Object's own properties are words too.
    expect(titleWords('The Constructor toString')).toEqual(['the', 'constructor', 'tostring']);
  });

  it('allows one edit', () => {
    expect(withinOne('stardwe', 'stardew')).toBe(true);
    expect(withinOne('knigth', 'knight')).toBe(true);
    expect(withinOne('rust', 'rusts')).toBe(true);
    expect(withinOne('rust', 'ruts')).toBe(true);
    expect(withinOne('rust', 'tsur')).toBe(false);
    expect(withinOne('abc', 'abcde')).toBe(false);
  });
});

describe('finding a game by what people type', () => {
  it('finds the searches that used to find nothing', () => {
    expect(top('dark souls 3')).toBe('DARK SOULS™ III');
    expect(top('gta v')).toBe('Grand Theft Auto V Legacy');
    expect(top('gtav')).toBe('Grand Theft Auto V Legacy');
    expect(top('counter strike')).toBe('Counter-Strike');
    expect(top('counter strike 2')).toBe('Counter-Strike 2');
    expect(top('baldurs gate 3')).toBe("Baldur's Gate 3");
    expect(top("baldur's gate")).toBe("Baldur's Gate 3");
    expect(top('half life 2')).toBe('Half-Life 2');
    expect(top('civ 6')).toBe("Sid Meier's Civilization® VI");
    expect(top('hades 2')).toBe('Hades II');
    expect(top('nier automata')).toBe('NieR:Automata™');
    expect(top('pokemon')).toBe('Pokémon Fan Game');
  });

  it('reads initials', () => {
    expect(top('rdr2')).toBe('Red Dead Redemption 2');
    expect(top('bg3')).toBe("Baldur's Gate 3");
    expect(top('l4d2')).toBe('Left 4 Dead 2');
    expect(top('hl2')).toBe('Half-Life 2');
    expect(top('esv')).toBe('The Elder Scrolls V: Skyrim Special Edition');
    // Two letters only when they are all the initials.
    expect(index.search('cs', 6).map((i) => games[i].title)).toEqual(['Counter-Strike', 'Cities: Skylines']);
    // Initials and a title's start are equally good: the more played wins.
    expect(index.search('ci', 6).map((i) => games[i].title)).toEqual(["Sid Meier's Civilization® VI", 'Cities: Skylines']);
  });

  it('forgives one typo, and ranks exact words first', () => {
    expect(top('stardwe valley')).toBe('Stardew Valley');
    expect(top('hollow knigth')).toBe('Hollow Knight');
    expect(index.search('rust', 6).map((i) => games[i].title)[0]).toBe('Rust');
    expect(index.search('witcher wild', 6).map((i) => games[i].title)).toEqual(['The Witcher 3: Wild Hunt']);
  });

  it('finds nothing for nothing, and skips what it is told to', () => {
    expect(index.search('', 6)).toEqual([]);
    expect(index.search('a', 6)).toEqual([]);
    // One letter is not a search, though "x" reads as 10.
    expect(index.search('x', 6)).toEqual([]);
    expect(index.find('v')).toBeNull();
    expect(index.search('zzzzqqq', 6)).toEqual([]);
    expect(index.search('counter strike', 6, new Set([3]))).toEqual([2]);
  });

  it('names a game only when it is named well', () => {
    expect(index.find('dark souls 3')).toBe(0);
    expect(index.find('rdr2')).toBe(9);
    expect(index.find('stardwe valley')).toBeNull();
    expect(index.exact('dark souls iii')).toBe(0);
    expect(index.exact('dark souls')).toBeNull();
  });

  it('gives the most played of games with the same words, and the first on a tie', () => {
    const same = [
      { id: 1, title: 'Doom', plays: 10 },
      { id: 2, title: 'DOOM', plays: 30 },
      { id: 3, title: 'Doom™', plays: 30 },
      { id: 4, title: 'Quake', plays: 0 },
      { id: 5, title: 'QUAKE', plays: 0 },
    ] as unknown as SliceGame[];
    const twins = new TitleIndex(same);
    expect(twins.exact('doom')).toBe(1);
    expect(twins.exact('quake')).toBe(3);
    expect(twins.exact('d')).toBeNull();
    expect(twins.exact('doom eternal')).toBeNull();
  });

  it('is built once per list of games', () => {
    expect(titleIndex(games)).toBe(titleIndex(games));
  });
});

describe('the shared goldens (src/whyfinder/serve/titles.py reads the same file)', () => {
  const goldens = JSON.parse(readFileSync(new URL('./__fixtures__/searches.json', import.meta.url), 'utf8')) as {
    games: { title: string; plays: number; reviews: number }[];
    cases: { q: string; hits: string[]; find: string | null; exact: string | null }[];
  };
  const shared = goldens.games.map((g, i) => ({ id: 1000 + i, tags: [], genres: [], year: 2020, price: 0, ...g }) as unknown as SliceGame);
  const twin = new TitleIndex(shared);
  const name = (i: number | null) => (i === null ? null : shared[i].title);

  it.each(goldens.cases)('$q', ({ q, hits, find, exact }) => {
    expect(twin.search(q, 6).map((i) => shared[i].title)).toEqual(hits);
    expect(name(twin.find(q))).toBe(find);
    expect(name(twin.exact(q))).toBe(exact);
  });
});

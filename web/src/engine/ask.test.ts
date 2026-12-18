/**
 * The ask box's browser twin (ADR-0023) against the Python one on the catalogue fixture: the same
 * tokens, the same BM25 ranking and scores, the same grounded sentences and shares.
 */
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { AskIndex, type Field, rrf, sentence, shares, tokenize, withTaste } from './ask';
import { type CatalogueFile, expandGames } from './catalogue';

const here = (path: string) => new URL(`./__fixtures__/catalogue/${path}`, import.meta.url);
const read = <T>(path: string): T => JSON.parse(readFileSync(here(path), 'utf8')) as T;
const file = read<CatalogueFile>('catalogue.json');
const docs = read<{ ids: number[]; docs: string[] }>('docs.json');
const want = read<{
  tokens: Record<string, string[]>;
  bm25: Record<string, [number, number][]>;
  sentences: { title: string; matches: [string, Field[]][]; reasons: [string, number][]; new: boolean; sentence: string }[];
  shares: [[string, number][], number, [string, number][]][];
}>('ask.json');

const index = new AskIndex(expandGames(file), docs.docs);

describe('the ask box in the browser', () => {
  it('tokenises like the Python twin', () => {
    for (const [text, tokens] of Object.entries(want.tokens)) expect(tokenize(text)).toEqual(tokens);
  });

  it('ranks and scores with BM25 like the Python twin', () => {
    for (const [q, ranked] of Object.entries(want.bm25)) {
      const s = index.bm25.scores(tokenize(q));
      const got = index.search(q, 10);
      expect(got.map((h) => h.game)).toEqual(ranked.map(([d]) => d));
      ranked.forEach(([d, score]) => expect(Math.abs(s[d] - score)).toBeLessThan(1e-9));
    }
  });

  it('writes the same grounded sentences and shares', () => {
    for (const c of want.sentences) {
      const text = sentence({ title: c.title, matches: c.matches.map(([term, fields]) => ({ term, fields })), reasons: c.reasons, isNew: c.new });
      expect(text).toBe(c.sentence);
    }
    for (const [parts, score, expected] of want.shares) expect(shares(parts, score)).toEqual(expected);
  });

  it('keeps filters, drops owned games and never adds what was not retrieved', () => {
    const allowed = Array.from({ length: file.n }, (_, i) => i % 2 === 0);
    expect(index.search('roguelike', 50, allowed).every((h) => h.game % 2 === 0)).toBe(true);
    expect(index.search('the and of')).toEqual([]);
    const hits = index.search('roguelike horror', 50);
    const scores = new Float64Array(file.n);
    scores[hits.at(-1)!.game] = 10;
    const outside = Array.from({ length: file.n }, (_, i) => i).find((i) => !hits.some((h) => h.game === i))!;
    scores[outside] = 99; // liked by the model but not retrieved: never returned
    const fused = withTaste(hits, scores, new Set([hits[0].game]));
    const retrieved = new Set(hits.map((h) => h.game));
    expect(fused.every(([g]) => retrieved.has(g) && g !== hits[0].game)).toBe(true);
    expect(fused[0][0]).toBe(hits.at(-1)!.game);
    expect(rrf([[1, 2], [2, 3]])[0][0]).toBe(2);
  });
});

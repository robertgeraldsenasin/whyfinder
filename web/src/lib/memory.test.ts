import { describe, expect, it } from 'vitest';
import { EMPTY, MAX_SKY, MEMORY_KEY, readMemory, readShare, shareUrl, withoutShare, writeMemory } from './memory';
import { NO_FILTERS } from './query';

const store = (value: string | null) => ({ getItem: (k: string) => (k === MEMORY_KEY ? value : null) });

describe('memory', () => {
  it('round-trips a sky, its filters, hidden and saved games', () => {
    const saved: Record<string, string> = {};
    const memory = { sky: [[620, 30], [400, 12]] as [number, number][], filters: { tags: ['Co-op'], maxPrice: 15, yearMin: 2010, yearMax: null }, hidden: [70], saved: [440] };
    writeMemory(memory, { setItem: (k, v) => (saved[k] = v) });
    expect(readMemory(store(saved[MEMORY_KEY]))).toEqual(memory);
  });

  it('reads nothing from nothing, and survives a broken or hostile store', () => {
    expect(readMemory(store(null))).toBeNull();
    expect(readMemory(store('not json'))).toBeNull();
    expect(readMemory(store('[1,2]'))).toEqual(EMPTY);
    expect(readMemory({ getItem: () => { throw new Error('denied'); } })).toBeNull();
    expect(readMemory(null)).toBeNull();
    const odd = JSON.stringify({
      sky: [[620, 1e9], [620, 3], [-1, 3], ['x', 3], [400, 'many'], 7, ...Array.from({ length: 20 }, (_, k) => [1000 + k, 1])],
      filters: { tags: ['Co-op', 'Co-op', 3, ''], maxPrice: -5, yearMin: 2014, yearMax: 2010 },
      hidden: [1, 1, 'a', 2.5, 3],
      saved: 'nope',
    });
    const m = readMemory(store(odd))!;
    expect(m.sky[0]).toEqual([620, 5000]);
    expect(m.sky[1]).toEqual([400, 20]);
    expect(m.sky).toHaveLength(MAX_SKY);
    expect(m.filters).toEqual({ tags: ['Co-op'], maxPrice: null, yearMin: 2010, yearMax: 2014 });
    expect(m.hidden).toEqual([1, 3]);
    expect(m.saved).toEqual([]);
  });

  it('does not throw when the store refuses to write', () => {
    expect(() => writeMemory(EMPTY, { setItem: () => { throw new Error('quota'); } })).not.toThrow();
  });
});

describe('share links', () => {
  const page = 'https://example.org/whyfinder/?api=x#hood';

  it('carry the sky and the filters, and read back the same', () => {
    const url = shareUrl(page, [[620, 30], [400, 12]], { tags: ['Co-op', 'Puzzle'], maxPrice: 15, yearMin: 2010, yearMax: 2014 });
    expect(url).toBe('https://example.org/whyfinder/?sky=620.30%2C400.12&tag=Co-op&tag=Puzzle&max=15&from=2010&to=2014');
    expect(readShare(new URL(url).search)).toEqual({ sky: [[620, 30], [400, 12]], filters: { tags: ['Co-op', 'Puzzle'], maxPrice: 15, yearMin: 2010, yearMax: 2014 } });
    expect(readShare(new URL(shareUrl(page, [[620, 30]], NO_FILTERS)).search)).toEqual({ sky: [[620, 30]], filters: NO_FILTERS });
  });

  it('ignore what is malformed and carry no sky when none is valid', () => {
    expect(readShare('?sky=620,abc.3,400.-4,620.9&max=x&from=1800')).toEqual({ sky: [[620, 20], [400, 0]], filters: NO_FILTERS });
    expect(readShare('?sky=abc')).toBeNull();
    expect(readShare('?sky=')).toBeNull();
    expect(readShare('?tag=Co-op')).toBeNull();
  });

  it('are dropped from the address once read', () => {
    expect(withoutShare('https://example.org/whyfinder/?sky=620.3&tag=A&max=1&api=x#hood')).toBe('https://example.org/whyfinder/?api=x#hood');
  });
});

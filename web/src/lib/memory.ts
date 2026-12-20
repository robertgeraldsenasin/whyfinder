/**
 * What this browser remembers, and what a link carries (#122). Games are kept by Steam ID, not by
 * index, so a memory survives a new catalogue: a game it no longer serves is dropped.
 *
 * - Memory (localStorage): your sky with its hours, the filters, the games you hid, the games you
 *   saved.
 * - A share link: `?sky=620.30,400.12` (ID.hours, at most twelve) with the filters as `tag=Co-op`
 *   (repeated), `max=15`, `from=2010`, `to=2014`. Anything malformed is ignored, not guessed.
 */
import { type Filters, NO_FILTERS } from './query';

export const MEMORY_KEY = 'whyfinder.sky.v1';
export const MAX_SKY = 12;
export const MAX_HOURS = 5000;

export interface Memory {
  sky: [number, number][];
  filters: Filters;
  hidden: number[];
  saved: number[];
}

export const EMPTY: Memory = { sky: [], filters: NO_FILTERS, hidden: [], saved: [] };

const isId = (x: unknown): x is number => Number.isInteger(x) && (x as number) > 0;
const hours = (x: unknown): number => (Number.isFinite(x) ? Math.min(MAX_HOURS, Math.max(0, Math.round(x as number))) : 20);
const year = (x: unknown): number | null => (Number.isInteger(x) && (x as number) >= 1970 && (x as number) <= 2100 ? (x as number) : null);

/** Filters from anything: a field that is not what it should be is dropped. */
export function cleanFilters(raw: unknown): Filters {
  const f = (raw ?? {}) as Partial<Record<keyof Filters, unknown>>;
  const tags = Array.isArray(f.tags) ? [...new Set(f.tags.filter((t): t is string => typeof t === 'string' && t.length > 0 && t.length < 60))].slice(0, 12) : [];
  const maxPrice = typeof f.maxPrice === 'number' && Number.isFinite(f.maxPrice) && f.maxPrice >= 0 ? f.maxPrice : null;
  let yearMin = year(f.yearMin);
  let yearMax = year(f.yearMax);
  if (yearMin !== null && yearMax !== null && yearMin > yearMax) [yearMin, yearMax] = [yearMax, yearMin];
  return { tags, maxPrice, yearMin, yearMax };
}

function cleanSky(raw: unknown): [number, number][] {
  if (!Array.isArray(raw)) return [];
  const seen = new Set<number>();
  const out: [number, number][] = [];
  for (const item of raw) {
    if (!Array.isArray(item) || !isId(item[0]) || seen.has(item[0])) continue;
    seen.add(item[0]);
    out.push([item[0], hours(item[1])]);
    if (out.length === MAX_SKY) break;
  }
  return out;
}

const cleanIds = (raw: unknown, limit = 500): number[] => (Array.isArray(raw) ? [...new Set(raw.filter(isId))].slice(0, limit) : []);

/** What this browser remembers, or nothing when there is nothing (or it cannot be read). */
export function readMemory(storage: Pick<Storage, 'getItem'> | null = globalThis.localStorage ?? null): Memory | null {
  try {
    const raw = JSON.parse(storage?.getItem(MEMORY_KEY) ?? 'null') as Partial<Record<keyof Memory, unknown>> | null;
    if (!raw || typeof raw !== 'object') return null;
    return { sky: cleanSky(raw.sky), filters: cleanFilters(raw.filters), hidden: cleanIds(raw.hidden), saved: cleanIds(raw.saved) };
  } catch {
    return null;
  }
}

export function writeMemory(memory: Memory, storage: Pick<Storage, 'setItem'> | null = globalThis.localStorage ?? null): void {
  try {
    storage?.setItem(MEMORY_KEY, JSON.stringify(memory));
  } catch {
    // Private mode or a full disk: the demo works without memory.
  }
}

/** The link that opens this sky (and its filters) anywhere. */
export function shareUrl(page: string, sky: [number, number][], f: Filters): string {
  const url = new URL(page);
  url.search = '';
  url.hash = '';
  const q = url.searchParams;
  q.set('sky', sky.map(([id, h]) => `${id}.${hours(h)}`).join(','));
  for (const t of f.tags) q.append('tag', t);
  if (f.maxPrice !== null) q.set('max', String(f.maxPrice));
  if (f.yearMin !== null) q.set('from', String(f.yearMin));
  if (f.yearMax !== null) q.set('to', String(f.yearMax));
  return url.toString();
}

/** The sky and filters a link carries, or null when it carries no sky. */
export function readShare(search: string): { sky: [number, number][]; filters: Filters } | null {
  const q = new URLSearchParams(search);
  const raw = q.get('sky');
  if (!raw) return null;
  const sky = cleanSky(
    raw.split(',').map((part) => {
      const [id, h] = part.split('.');
      return [Number(id), h === undefined || h === '' ? 20 : Number(h)];
    }),
  );
  if (!sky.length) return null;
  const num = (k: string) => (q.get(k) !== null && q.get(k) !== '' ? Number(q.get(k)) : undefined);
  return { sky, filters: cleanFilters({ tags: q.getAll('tag'), maxPrice: num('max'), yearMin: num('from'), yearMax: num('to') }) };
}

/** The address without the share parameters, so a reload uses memory, not the link again. */
export function withoutShare(href: string): string {
  const url = new URL(href);
  for (const k of ['sky', 'tag', 'max', 'from', 'to']) url.searchParams.delete(k);
  return url.toString();
}

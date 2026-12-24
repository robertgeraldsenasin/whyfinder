/**
 * Engraving geometry for the silver observatory (ADR-0027): the curves a rose engine cuts, and
 * the marks on an instrument's limb and a chart's margin. Pure functions; drawing is the sky's job.
 */

export type Point = [number, number];

/**
 * One pass of a rose engine: a closed curve around the origin whose radius swells and narrows
 * `petals` times a turn, between `radius` and `radius * (1 - depth)`. Shifting `phase` a little
 * between passes is what makes guilloché shimmer.
 */
export function rosette(petals: number, radius: number, depth: number, phase = 0, steps = Math.max(48, petals * 16)): Point[] {
  if (!Number.isInteger(petals) || petals < 1) throw new RangeError('a rosette has one petal or more');
  if (!(radius > 0) || depth < 0 || depth > 1) throw new RangeError('radius above 0, depth from 0 to 1');
  const points: Point[] = [];
  for (let i = 0; i < steps; i++) {
    const a = (i / steps) * Math.PI * 2;
    const r = radius * (1 - depth / 2 + (depth / 2) * Math.cos(petals * a + phase));
    points.push([r * Math.cos(a), r * Math.sin(a)]);
  }
  return points;
}

const NUMERALS: [number, string][] = [
  [1000, 'M'],
  [900, 'CM'],
  [500, 'D'],
  [400, 'CD'],
  [100, 'C'],
  [90, 'XC'],
  [50, 'L'],
  [40, 'XL'],
  [10, 'X'],
  [9, 'IX'],
  [5, 'V'],
  [4, 'IV'],
  [1, 'I'],
];

/** 1 to 3999 as a Roman numeral, as an instrument's hours are cut. */
export function roman(n: number): string {
  if (!Number.isInteger(n) || n < 1 || n > 3999) throw new RangeError('roman numerals run from 1 to 3999');
  let out = '';
  let left = n;
  for (const [value, mark] of NUMERALS) {
    while (left >= value) {
      out += mark;
      left -= value;
    }
  }
  return out;
}

/** A graduation: where it is, and how long a mark it gets (0 the longest). */
export interface Tick {
  at: number;
  rank: 0 | 1 | 2;
}

/**
 * The marks around a limb: `count` of them, evenly, as angles in radians from 0. Every `major`-th
 * is rank 0, every `mid`-th rank 1, the rest rank 2.
 */
export function limbTicks(count: number, major: number, mid: number): Tick[] {
  if (!Number.isInteger(count) || count < 1) throw new RangeError('a limb has one mark or more');
  return Array.from({ length: count }, (_, i) => ({
    at: (i / count) * Math.PI * 2,
    rank: i % major === 0 ? 0 : i % mid === 0 ? 1 : 2,
  }));
}

/** How finely one unit can be divided so that marks stay `minGap` pixels apart or more. */
export function division(pxPerUnit: number, choices: number[], minGap = 8): number {
  let best = choices[0] ?? 1;
  for (const parts of choices) if (pxPerUnit / parts >= minGap && parts > best) best = parts;
  return best;
}

/**
 * The marks along a chart's margin for the stretch of the map it shows, `lo` to `hi` in units
 * (an hour of right ascension, ten degrees of declination), each unit cut into `parts`. A whole
 * unit is rank 0, a half rank 1, the rest rank 2. Capped, so a slip in the camera cannot ask for
 * a million marks.
 */
export function chartTicks(lo: number, hi: number, parts: number, cap = 600): Tick[] {
  if (!(hi > lo) || !Number.isInteger(parts) || parts < 1) return [];
  const first = Math.ceil(lo * parts - 1e-9);
  const last = Math.floor(hi * parts + 1e-9);
  if (last - first + 1 > cap) return [];
  const ticks: Tick[] = [];
  for (let k = first; k <= last; k++) {
    const within = ((k % parts) + parts) % parts;
    // + 0 turns the -0 that ceil can give into 0.
    ticks.push({ at: k / parts + 0, rank: within === 0 ? 0 : parts % 2 === 0 && within === parts / 2 ? 1 : 2 });
  }
  return ticks;
}

/** The hour cut at a whole unit of right ascension: I to XXIV, round and round. */
export const hourMark = (unit: number): string => roman(((((Math.round(unit) - 1) % 24) + 24) % 24) + 1);

import { describe, expect, it } from 'vitest';
import { chartTicks, division, hourMark, limbTicks, roman, rosette } from './engrave';

describe('the rose engine', () => {
  it('cuts a closed curve between the radius and its depth', () => {
    const points = rosette(12, 100, 0.2);
    expect(points.length).toBe(192);
    const radii = points.map(([x, y]) => Math.hypot(x, y));
    expect(Math.max(...radii)).toBeCloseTo(100, 6);
    expect(Math.min(...radii)).toBeGreaterThanOrEqual(80 - 1e-9);
  });

  it('repeats every petal', () => {
    const petals = 8;
    const points = rosette(petals, 50, 0.5, 0.3, petals * 10);
    const turn = (Math.PI * 2) / petals;
    const [x, y] = points[3];
    const [u, v] = points[13];
    expect(u).toBeCloseTo(x * Math.cos(turn) - y * Math.sin(turn), 9);
    expect(v).toBeCloseTo(x * Math.sin(turn) + y * Math.cos(turn), 9);
  });

  it('is a circle at no depth, and refuses nonsense', () => {
    expect(rosette(5, 10, 0).every(([x, y]) => Math.abs(Math.hypot(x, y) - 10) < 1e-9)).toBe(true);
    expect(() => rosette(0, 10, 0.1)).toThrow(RangeError);
    expect(() => rosette(2.5, 10, 0.1)).toThrow(RangeError);
    expect(() => rosette(4, 0, 0.1)).toThrow(RangeError);
    expect(() => rosette(4, 10, 1.5)).toThrow(RangeError);
  });
});

describe('roman numerals', () => {
  it('cuts the hours and the awkward ones', () => {
    expect([1, 4, 9, 12, 14, 19, 24].map(roman)).toEqual(['I', 'IV', 'IX', 'XII', 'XIV', 'XIX', 'XXIV']);
    expect(roman(1888)).toBe('MDCCCLXXXVIII');
    expect(roman(3999)).toBe('MMMCMXCIX');
  });

  it('refuses what Rome could not write', () => {
    for (const n of [0, -3, 4000, 2.5, Number.NaN]) expect(() => roman(n)).toThrow(RangeError);
  });

  it('wraps the hours round the day', () => {
    expect([1, 24, 25, 0, -1, 48].map(hourMark)).toEqual(['I', 'XXIV', 'I', 'XXIV', 'XXIII', 'XXIV']);
  });
});

describe('graduations', () => {
  it('marks a limb evenly, with long, middling and short marks', () => {
    const ticks = limbTicks(360, 15, 5);
    expect(ticks.length).toBe(360);
    expect(ticks.filter((t) => t.rank === 0).length).toBe(24);
    expect(ticks.filter((t) => t.rank === 1).length).toBe(48);
    expect(ticks[90].at).toBeCloseTo(Math.PI / 2, 12);
    expect(() => limbTicks(0, 1, 1)).toThrow(RangeError);
  });

  it('divides a unit as finely as the gap allows', () => {
    const choices = [1, 2, 4, 12, 60];
    expect(division(5, choices)).toBe(1);
    expect(division(40, choices)).toBe(4);
    expect(division(100, choices)).toBe(12);
    expect(division(10_000, choices)).toBe(60);
  });

  it('marks the stretch of chart in view, and only that', () => {
    const ticks = chartTicks(0.9, 2.1, 4);
    expect(ticks.map((t) => t.at)).toEqual([1, 1.25, 1.5, 1.75, 2]);
    expect(ticks.map((t) => t.rank)).toEqual([0, 2, 1, 2, 0]);
    expect(chartTicks(-0.3, 0.3, 2)).toEqual([{ at: 0, rank: 0 }]);
    expect(chartTicks(-0.6, 0.1, 2).map((t) => t.at)).toEqual([-1, -0.5, 0].slice(1));
  });

  it('gives no marks for an empty stretch or an absurd one', () => {
    expect(chartTicks(2, 1, 4)).toEqual([]);
    expect(chartTicks(0, 1, 0)).toEqual([]);
    expect(chartTicks(0, 1e9, 60)).toEqual([]);
    expect(chartTicks(Number.NaN, 1, 4)).toEqual([]);
  });
});

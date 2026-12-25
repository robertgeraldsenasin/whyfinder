import { describe, expect, it } from 'vitest';
import { buildRete, comet, cometDue, COMET_GAP, drawChartFrame, drawComet, drawCrossWires, drawIris, drawRete, drawReteArt, glide, type ChartView } from './observatory';

/** A canvas context that only writes down what it was asked to do. */
function recorder() {
  const calls: [string, ...unknown[]][] = [];
  const held: Record<string, unknown> = {};
  const ctx = new Proxy(held, {
    get(target, key: string) {
      if (key in target) return target[key];
      return (...args: unknown[]) => {
        calls.push([key, ...args]);
        return key === 'createLinearGradient' ? { addColorStop: () => undefined } : undefined;
      };
    },
    set(target, key: string, value) {
      target[key] = value;
      return true;
    },
  }) as unknown as CanvasRenderingContext2D;
  const count = (name: string) => calls.filter((c) => c[0] === name).length;
  const texts = () => calls.filter((c) => c[0] === 'fillText').map((c) => String(c[1]));
  return { ctx, calls, count, texts };
}

const stage = { x: 100, y: 50, w: 600, h: 500 };
const whole: ChartView = { stage, left: 0, right: 1, top: 0, bottom: 1, font: 'serif' };

describe('the rete', () => {
  it('is cut with all 24 hours, and leaves the canvas as it found it', () => {
    const r = recorder();
    drawReteArt(r.ctx, 1000, 'serif');
    expect(r.texts()).toHaveLength(24);
    expect(r.texts()).toEqual(expect.arrayContaining(['I', 'XII', 'XXIV']));
    expect(r.count('save')).toBe(r.count('restore'));
    expect(() => drawReteArt(r.ctx, 0, 'serif')).toThrow(RangeError);
  });

  it('is built no larger than 1,600 pixels and no smaller than 64', () => {
    const made = () => ({ width: 0, height: 0, getContext: () => null }) as unknown as HTMLCanvasElement;
    expect(buildRete(2000, 2, 'serif', made).width).toBe(1600);
    expect(buildRete(700, 2, 'serif', made).height).toBe(1400);
    expect(buildRete(1, 1, 'serif', made).width).toBe(64);
  });

  it('is not drawn when it would not show', () => {
    const r = recorder();
    drawRete(r.ctx, {} as CanvasImageSource, 0, 0, 500, 1, 0);
    drawRete(r.ctx, {} as CanvasImageSource, 0, 0, 0, 1, 0.5);
    expect(r.calls).toHaveLength(0);
    drawRete(r.ctx, {} as CanvasImageSource, 10, 20, 500, 1, 0.5);
    expect(r.count('drawImage')).toBe(1);
  });
});

describe('the chart frame', () => {
  it('rules the stage twice and figures the hours and degrees that have room', () => {
    const r = recorder();
    drawChartFrame(r.ctx, whole);
    expect(r.count('strokeRect')).toBe(2);
    expect(r.texts()).toEqual(expect.arrayContaining(['XII', '+50°', '−50°']));
    expect(r.texts()).not.toContain('XIII');
    expect(r.count('save')).toBe(r.count('restore'));
  });

  it('moves its marks with the camera', () => {
    const r = recorder();
    drawChartFrame(r.ctx, { ...whole, left: 0.25, right: 0.75 });
    expect(r.texts()).toContain('XII');
    expect(r.texts()).not.toContain('II');
    expect(r.texts()).not.toContain('XXII');
  });

  it('divides finer as the camera closes in', () => {
    const wide = recorder();
    drawChartFrame(wide.ctx, whole);
    const close = recorder();
    drawChartFrame(close.ctx, { ...whole, left: 0.5, right: 0.5 + 1 / 24, top: 0.5, bottom: 0.5 + 1 / 18 });
    // One hour and ten degrees fill the stage, cut into sixty and ten; the whole sky showed 24 hours
    // cut into two. A twenty-fourth of the sky now carries nearly as many marks as all of it did.
    expect(close.count('lineTo')).toBeGreaterThan((wide.count('lineTo') / 24) * 10);
    expect(close.count('lineTo')).toBeGreaterThan(120);
  });

  it('gives a short phone band the rules and marks without the figures', () => {
    const r = recorder();
    drawChartFrame(r.ctx, { ...whole, stage: { x: 0, y: 120, w: 360, h: 210 } });
    expect(r.count('strokeRect')).toBe(2);
    expect(r.texts()).toHaveLength(0);
  });

  it('draws nothing on a stage too small, or for a view turned inside out', () => {
    const r = recorder();
    drawChartFrame(r.ctx, { ...whole, stage: { x: 0, y: 0, w: 80, h: 60 } });
    drawChartFrame(r.ctx, { ...whole, left: 1, right: 0 });
    drawChartFrame(r.ctx, { ...whole, top: Number.NaN });
    expect(r.calls).toHaveLength(0);
  });
});

describe('the cross-wires', () => {
  it('cross at the star with a pointer on each margin', () => {
    const r = recorder();
    drawCrossWires(r.ctx, stage, 400, 300);
    expect(r.count('fill')).toBe(4);
    expect(r.count('stroke')).toBe(1);
    // Four wires, each stopping short of the star.
    const wires = r.calls.filter((c) => c[0] === 'lineTo').slice(0, 4);
    expect(wires.map((c) => [c[1], c[2]])).toEqual([
      [400.5, 276],
      [400.5, 532],
      [376, 300.5],
      [682, 300.5],
    ]);
    expect(r.count('save')).toBe(r.count('restore'));
  });

  it('are not drawn for a star off the plate, or on a stage too small', () => {
    const r = recorder();
    drawCrossWires(r.ctx, stage, 90, 300);
    drawCrossWires(r.ctx, stage, 400, 40);
    drawCrossWires(r.ctx, stage, Number.NaN, 300);
    drawCrossWires(r.ctx, { x: 0, y: 0, w: 80, h: 60 }, 40, 30);
    expect(r.calls).toHaveLength(0);
  });

  it('leave out a wire that would have no length', () => {
    const r = recorder();
    // Close under the top margin: no wire above the star, three others.
    drawCrossWires(r.ctx, stage, 400, 80);
    expect(r.calls.filter((c) => c[0] === 'moveTo' && c[1] === 400.5 && c[2] === 68)).toHaveLength(0);
    expect(r.calls.filter((c) => c[0] === 'moveTo' && c[1] === 400.5)).toHaveLength(1);
    expect(r.count('fill')).toBe(4);
  });
});

describe('a glide', () => {
  it('closes on its target and lands exactly', () => {
    const once = glide(0, 100, 140);
    expect(once).toBeGreaterThan(60);
    expect(once).toBeLessThan(70);
    let at = 0;
    for (let i = 0; i < 200; i++) at = glide(at, 100, 16);
    expect(at).toBe(100);
  });

  it('stays put for no time, and starts at the target when it has no start', () => {
    expect(glide(12, 100, 0)).toBe(12);
    expect(glide(12, 100, -5)).toBe(12);
    expect(glide(Number.NaN, 100, 16)).toBe(100);
    expect(glide(12, Number.NaN, 16)).toBe(12);
    expect(glide(12, 100, 16, 0)).toBe(100);
  });
});

describe('the iris', () => {
  it('covers the stage outside its aperture while it opens', () => {
    const r = recorder();
    drawIris(r.ctx, stage, 0.4);
    expect(r.calls.some((c) => c[0] === 'fill' && c[1] === 'evenodd')).toBe(true);
    expect(r.count('save')).toBe(r.count('restore'));
  });

  it('is gone once open, and never drawn for a time that is not one', () => {
    const r = recorder();
    drawIris(r.ctx, stage, 1);
    drawIris(r.ctx, stage, 1.7);
    drawIris(r.ctx, stage, -0.1);
    drawIris(r.ctx, stage, Number.NaN);
    expect(r.calls).toHaveLength(0);
  });
});

describe('comets', () => {
  it('come between the shortest and the longest wait, whatever is rolled', () => {
    expect(cometDue(1000, 0)).toBe(1000 + COMET_GAP[0]);
    expect(cometDue(1000, 1)).toBe(1000 + COMET_GAP[1]);
    expect(cometDue(1000, 7)).toBe(1000 + COMET_GAP[1]);
    expect(cometDue(1000, -2)).toBe(1000 + COMET_GAP[0]);
  });

  it('start on the stage and fall across it, either way', () => {
    const left = comet(0, stage, 0.5, 0.2, 0.5);
    const right = comet(0, stage, 0.5, 0.8, 0.5);
    expect(left.dx).toBeLessThan(0);
    expect(right.dx).toBeGreaterThan(0);
    for (const c of [left, right]) {
      expect(c.x).toBeGreaterThanOrEqual(stage.x);
      expect(c.x).toBeLessThanOrEqual(stage.x + stage.w);
      expect(c.y).toBeGreaterThanOrEqual(stage.y);
      expect(c.dy).toBeGreaterThan(0);
    }
  });

  it('are drawn only while they live', () => {
    const c = comet(1000, stage, 0.5, 0.2, 0);
    const before = recorder();
    expect(drawComet(before.ctx, c, stage, 900)).toBe(true);
    expect(before.calls).toHaveLength(0);
    const during = recorder();
    expect(drawComet(during.ctx, c, stage, 1000 + c.life / 2)).toBe(true);
    expect(during.count('stroke')).toBe(1);
    const after = recorder();
    expect(drawComet(after.ctx, c, stage, 1000 + c.life)).toBe(false);
    expect(drawComet(after.ctx, c, stage, Number.NaN)).toBe(false);
    expect(after.calls).toHaveLength(0);
  });
});

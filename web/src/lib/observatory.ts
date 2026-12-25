/**
 * The silver observatory on canvas (ADR-0027): the rete that sits behind the stars, the graduated
 * frame on the stage, the dome's iris and the odd comet. The sky calls these; the geometry is in
 * engrave.ts. Nothing here keeps time or draws on its own.
 */
import { chartTicks, division, hourMark, limbTicks, rosette, type Point } from './engrave';

/** Silver, as an rgb triple for rgba(). The sky is a night window in both themes, so it is one colour. */
export const SILVER = '214, 219, 232';
const NIGHT = '11, 7, 16';

type Ctx = CanvasRenderingContext2D;
export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

const silver = (alpha: number): string => `rgba(${SILVER}, ${alpha})`;

function trace(g: Ctx, points: Point[]): void {
  g.beginPath();
  points.forEach(([x, y], i) => (i === 0 ? g.moveTo(x, y) : g.lineTo(x, y)));
  g.closePath();
  g.stroke();
}

function ring(g: Ctx, x: number, y: number, r: number): void {
  g.beginPath();
  g.arc(x, y, r, 0, Math.PI * 2);
  g.stroke();
}

/**
 * Cut the rete into `g`, a square canvas `size` across: an astrolabe's limb with its hours, the
 * tropics and the off-centre ecliptic, and two bands of guilloché between them.
 */
export function drawReteArt(g: Ctx, size: number, font: string): void {
  if (!(size > 0)) throw new RangeError('the rete needs a size');
  const R = size / 2;
  g.save();
  g.translate(R, R);
  g.lineWidth = Math.max(1, size / 1100);

  // The limb: two rules, 360 degrees, and the 24 hours in Roman numerals.
  g.strokeStyle = silver(0.9);
  ring(g, 0, 0, R * 0.985);
  ring(g, 0, 0, R * 0.925);
  for (const t of limbTicks(360, 15, 5)) {
    const inner = R * (t.rank === 0 ? 0.925 : t.rank === 1 ? 0.945 : 0.96);
    g.beginPath();
    g.moveTo(Math.cos(t.at) * inner, Math.sin(t.at) * inner);
    g.lineTo(Math.cos(t.at) * R * 0.985, Math.sin(t.at) * R * 0.985);
    g.stroke();
  }
  g.fillStyle = silver(0.95);
  g.font = `400 ${Math.round(R * 0.034)}px ${font}`;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  for (let hour = 1; hour <= 24; hour++) {
    const a = (hour / 24) * Math.PI * 2 - Math.PI / 2;
    g.save();
    g.translate(Math.cos(a) * R * 0.895, Math.sin(a) * R * 0.895);
    g.rotate(a + Math.PI / 2);
    g.fillText(hourMark(hour), 0, 0);
    g.restore();
  }

  // The outer band of guilloché: one rosette, cut again and again a little further round.
  g.strokeStyle = silver(0.5);
  const passes = 12;
  for (let k = 0; k < passes; k++) trace(g, rosette(24, R * 0.86, 0.17, (k / passes) * Math.PI * 2, 720));

  // The tropics and the equator, and the ecliptic touching both tropics, as on a real plate.
  g.strokeStyle = silver(0.75);
  for (const r of [0.66, 0.44, 0.29]) ring(g, 0, 0, R * r);
  const ecliptic = (0.66 + 0.29) / 2;
  const off = (0.66 - 0.29) / 2;
  ring(g, 0, R * off, R * ecliptic);
  ring(g, 0, R * off, R * (ecliptic - 0.022));
  for (const t of limbTicks(72, 6, 3)) {
    const inner = R * (ecliptic - (t.rank === 0 ? 0.022 : t.rank === 1 ? 0.015 : 0.009));
    g.beginPath();
    g.moveTo(Math.cos(t.at) * inner, R * off + Math.sin(t.at) * inner);
    g.lineTo(Math.cos(t.at) * R * ecliptic, R * off + Math.sin(t.at) * R * ecliptic);
    g.stroke();
  }
  g.strokeStyle = silver(0.35);
  g.beginPath();
  g.moveTo(-R * 0.925, 0);
  g.lineTo(R * 0.925, 0);
  g.moveTo(0, -R * 0.925);
  g.lineTo(0, R * 0.925);
  g.stroke();

  // The rose at the pin.
  g.strokeStyle = silver(0.55);
  for (let k = 0; k < 8; k++) trace(g, rosette(12, R * 0.24, 0.55, (k / 8) * Math.PI * 2, 360));
  ring(g, 0, 0, R * 0.03);
  g.restore();
}

/** The rete on its own canvas, at most 1,600 pixels across however sharp the screen. */
export function buildRete(across: number, dpr: number, font: string, make: () => HTMLCanvasElement = () => document.createElement('canvas')): HTMLCanvasElement {
  const size = Math.max(64, Math.min(1600, Math.round(across * dpr)));
  const canvas = make();
  canvas.width = size;
  canvas.height = size;
  const g = canvas.getContext('2d');
  if (g) drawReteArt(g, size, font);
  return canvas;
}

/** The rete behind the stars, `across` wide, turned by `angle`. */
export function drawRete(ctx: Ctx, rete: CanvasImageSource, cx: number, cy: number, across: number, angle: number, alpha: number): void {
  if (!(alpha > 0) || !(across > 0)) return;
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(angle);
  ctx.globalAlpha = alpha;
  ctx.drawImage(rete, -across / 2, -across / 2, across, across);
  ctx.restore();
}

/** What the frame needs to know of the camera: the stage, and the map under two of its corners. */
export interface ChartView {
  stage: Box;
  /** Map coordinates (0 to 1 across the whole sky) at the stage's left, right, top and bottom. */
  left: number;
  right: number;
  top: number;
  bottom: number;
  font: string;
}

/** Hours of right ascension across the map, and tens of degrees of declination down it. */
const HOURS = 24;
const TENS = 18;

/**
 * The stage as a chart's plate: a double rule with graduations between the rules that belong to
 * the map, so they slide as you pan and divide as you zoom; hours in Roman numerals along the
 * top and degrees down the left. A short phone band gets the rules and marks without the figures.
 */
export function drawChartFrame(ctx: Ctx, v: ChartView): void {
  const { stage } = v;
  if (stage.w < 120 || stage.h < 90 || !(v.right > v.left) || !(v.bottom > v.top)) return;
  const compact = stage.h < 260 || stage.w < 300;
  // Clear of the rounded corners the band has by day.
  const inset = compact ? 7 : 8;
  const band = compact ? 6 : 10;
  const x0 = stage.x + inset;
  const y0 = stage.y + inset;
  const w = stage.w - inset * 2;
  const h = stage.h - inset * 2;

  ctx.save();
  ctx.globalAlpha = 1;
  ctx.lineWidth = 1;
  ctx.strokeStyle = silver(0.55);
  ctx.strokeRect(x0 + 0.5, y0 + 0.5, w - 1, h - 1);
  ctx.strokeStyle = silver(0.26);
  ctx.strokeRect(x0 + band + 0.5, y0 + band + 0.5, w - band * 2 - 1, h - band * 2 - 1);

  // Marks along the top and bottom (hours), then the sides (degrees), kept out of the corners.
  const acrossPx = stage.w / ((v.right - v.left) * HOURS);
  const downPx = stage.h / ((v.bottom - v.top) * TENS);
  const hourParts = division(acrossPx, [1, 2, 4, 12, 60], 7);
  const tenParts = division(downPx, [1, 2, 5, 10], 7);
  const lengths = [band, band * 0.62, band * 0.36];
  ctx.strokeStyle = silver(0.6);
  ctx.beginPath();
  const hours = chartTicks(v.left * HOURS, v.right * HOURS, hourParts);
  for (const t of hours) {
    const x = Math.round(stage.x + ((t.at / HOURS - v.left) / (v.right - v.left)) * stage.w) + 0.5;
    if (x < x0 + band || x > x0 + w - band) continue;
    ctx.moveTo(x, y0);
    ctx.lineTo(x, y0 + lengths[t.rank]);
    ctx.moveTo(x, y0 + h);
    ctx.lineTo(x, y0 + h - lengths[t.rank]);
  }
  const tens = chartTicks(v.top * TENS, v.bottom * TENS, tenParts);
  for (const t of tens) {
    const y = Math.round(stage.y + ((t.at / TENS - v.top) / (v.bottom - v.top)) * stage.h) + 0.5;
    if (y < y0 + band || y > y0 + h - band) continue;
    ctx.moveTo(x0, y);
    ctx.lineTo(x0 + lengths[t.rank], y);
    ctx.moveTo(x0 + w, y);
    ctx.lineTo(x0 + w - lengths[t.rank], y);
  }
  ctx.stroke();

  // A four-pointed star in each corner, where the bands cross.
  ctx.fillStyle = silver(0.8);
  const s = band * 0.42;
  for (const [cx, cy] of [
    [x0 + band / 2, y0 + band / 2],
    [x0 + w - band / 2, y0 + band / 2],
    [x0 + band / 2, y0 + h - band / 2],
    [x0 + w - band / 2, y0 + h - band / 2],
  ]) {
    ctx.beginPath();
    ctx.moveTo(cx, cy - s);
    ctx.quadraticCurveTo(cx, cy, cx + s, cy);
    ctx.quadraticCurveTo(cx, cy, cx, cy + s);
    ctx.quadraticCurveTo(cx, cy, cx - s, cy);
    ctx.quadraticCurveTo(cx, cy, cx, cy - s);
    ctx.fill();
  }

  if (!compact) {
    ctx.fillStyle = silver(0.8);
    ctx.font = `italic 400 12px ${v.font}`;
    ctx.textBaseline = 'top';
    ctx.textAlign = 'center';
    // Figures only where they have room: every hour, or every second, third, sixth.
    const everyHour = [1, 2, 3, 6, 12].find((n) => acrossPx * n >= 46) ?? 24;
    for (const t of hours) {
      if (t.rank !== 0 || ((Math.round(t.at) % everyHour) + everyHour) % everyHour !== 0) continue;
      const x = stage.x + ((t.at / HOURS - v.left) / (v.right - v.left)) * stage.w;
      if (x < x0 + band + 26 || x > x0 + w - band - 26) continue;
      ctx.fillText(hourMark(t.at), x, y0 + band + 4);
    }
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    const everyTen = [1, 2, 3, 6].find((n) => downPx * n >= 30) ?? 9;
    for (const t of tens) {
      const unit = Math.round(t.at);
      const degrees = 90 - unit * 10;
      if (t.rank !== 0 || Math.abs(degrees) > 90 || ((unit % everyTen) + everyTen) % everyTen !== 0) continue;
      const y = stage.y + ((t.at / TENS - v.top) / (v.bottom - v.top)) * stage.h;
      if (y < y0 + band + 22 || y > y0 + h - band - 14) continue;
      ctx.fillText(`${degrees > 0 ? '+' : degrees < 0 ? '−' : ''}${Math.abs(degrees)}°`, x0 + band + 5, y);
    }
  }
  ctx.restore();
}

/**
 * One step of a glide from `from` towards `to`, `dt` ms on, closing about two thirds of the gap
 * every `tau` ms. It lands exactly once it is within a third of a pixel, and starts at `to` if it
 * has nowhere to start from.
 */
export function glide(from: number, to: number, dt: number, tau = 140): number {
  if (!Number.isFinite(to)) return from;
  if (!Number.isFinite(from) || !(tau > 0)) return to;
  if (!(dt > 0)) return from;
  const next = to + (from - to) * Math.exp(-dt / tau);
  return Math.abs(next - to) < 1 / 3 ? to : next;
}

/**
 * The chart reads a star: faint cross-wires through (x, y) that stop short of it, and a pointer
 * on each of the frame's four margins at its hour and its degree. Nothing if the star is off the
 * plate.
 */
export function drawCrossWires(ctx: Ctx, stage: Box, x: number, y: number): void {
  if (stage.w < 120 || stage.h < 90) return;
  const compact = stage.h < 260 || stage.w < 300;
  const inset = compact ? 7 : 8;
  const band = compact ? 6 : 10;
  const left = stage.x + inset + band;
  const right = stage.x + stage.w - inset - band;
  const top = stage.y + inset + band;
  const bottom = stage.y + stage.h - inset - band;
  if (!(x > left && x < right && y > top && y < bottom)) return;
  const clear = 24;
  ctx.save();
  ctx.lineWidth = 1;
  ctx.strokeStyle = silver(0.2);
  ctx.beginPath();
  const px = Math.round(x) + 0.5;
  const py = Math.round(y) + 0.5;
  if (y - clear > top) {
    ctx.moveTo(px, top);
    ctx.lineTo(px, y - clear);
  }
  if (y + clear < bottom) {
    ctx.moveTo(px, y + clear);
    ctx.lineTo(px, bottom);
  }
  if (x - clear > left) {
    ctx.moveTo(left, py);
    ctx.lineTo(x - clear, py);
  }
  if (x + clear < right) {
    ctx.moveTo(x + clear, py);
    ctx.lineTo(right, py);
  }
  ctx.stroke();
  // The pointers: small silver darts on the margins, tips towards the star.
  ctx.fillStyle = silver(0.95);
  const half = band * 0.42;
  const dart = (tx: number, ty: number, dx: number, dy: number): void => {
    ctx.beginPath();
    ctx.moveTo(tx, ty);
    ctx.lineTo(tx - dx * band - dy * half, ty - dy * band - dx * half);
    ctx.lineTo(tx - dx * band + dy * half, ty - dy * band + dx * half);
    ctx.closePath();
    ctx.fill();
  };
  dart(x, top, 0, 1);
  dart(x, bottom, 0, -1);
  dart(left, y, 1, 0);
  dart(right, y, -1, 0);
  ctx.restore();
}

/** How long the dome takes to open, in ms. */
export const IRIS_MS = 1300;

/**
 * The dome's iris over the stage, `u` of the way open (0 shut, 1 gone): night outside a growing
 * aperture, nine blades drawing back, a silver rim that fades as it clears the stage.
 */
export function drawIris(ctx: Ctx, stage: Box, u: number): void {
  if (!(u >= 0) || u >= 1) return;
  const cx = stage.x + stage.w / 2;
  const cy = stage.y + stage.h / 2;
  const full = Math.hypot(stage.w, stage.h) / 2 + 12;
  const eased = 1 - (1 - u) ** 3;
  const r = full * eased;
  ctx.save();
  ctx.beginPath();
  ctx.rect(stage.x, stage.y, stage.w, stage.h);
  ctx.clip();
  ctx.beginPath();
  ctx.rect(stage.x, stage.y, stage.w, stage.h);
  ctx.arc(cx, cy, r, 0, Math.PI * 2, true);
  ctx.fillStyle = `rgba(${NIGHT}, ${0.94 * (1 - u * 0.25)})`;
  ctx.fill('evenodd');
  ctx.lineWidth = 1;
  ctx.strokeStyle = silver(0.35 * (1 - u));
  ctx.beginPath();
  for (let k = 0; k < 9; k++) {
    const a = (k / 9) * Math.PI * 2 + eased * 0.9;
    const px = cx + Math.cos(a) * r;
    const py = cy + Math.sin(a) * r;
    ctx.moveTo(px, py);
    ctx.lineTo(px - Math.sin(a) * full * 1.6, py + Math.cos(a) * full * 1.6);
  }
  ctx.stroke();
  ctx.strokeStyle = silver(0.9 * (1 - u));
  ctx.lineWidth = 1.5;
  ctx.shadowColor = silver(0.8);
  ctx.shadowBlur = 14;
  ring(ctx, cx, cy, r);
  ctx.restore();
}

/** A comet: where it starts, how far it goes, when, and for how long. */
export interface Comet {
  born: number;
  life: number;
  x: number;
  y: number;
  dx: number;
  dy: number;
}

/** The quietest and the longest wait between comets, in ms. */
export const COMET_GAP: [number, number] = [14_000, 30_000];

/** When the next comet comes after `now`, given a number from 0 to 1. */
export const cometDue = (now: number, roll: number): number => now + COMET_GAP[0] + Math.min(1, Math.max(0, roll)) * (COMET_GAP[1] - COMET_GAP[0]);

/** A comet across the upper part of the stage, from three rolls of 0 to 1: where, which way, how far. */
export function comet(now: number, stage: Box, where: number, way: number, far: number): Comet {
  const leftward = way < 0.5;
  const length = stage.w * (0.35 + 0.3 * far);
  const slope = 0.28 + 0.2 * way;
  return {
    born: now,
    life: 1100 + 500 * far,
    x: stage.x + stage.w * (leftward ? 0.55 + 0.4 * where : 0.05 + 0.4 * where),
    y: stage.y + stage.h * (0.08 + 0.3 * far),
    dx: leftward ? -length : length,
    dy: length * slope,
  };
}

/** Draw a comet at `time`; false once it has gone. */
export function drawComet(ctx: Ctx, c: Comet, stage: Box, time: number): boolean {
  const u = (time - c.born) / c.life;
  if (!(u >= 0) || u >= 1) return u < 0;
  const eased = 1 - (1 - u) ** 2;
  const hx = c.x + c.dx * eased;
  const hy = c.y + c.dy * eased;
  const len = Math.hypot(c.dx, c.dy) || 1;
  const tail = 110 * Math.sin(Math.PI * u);
  const tx = hx - (c.dx / len) * tail;
  const ty = hy - (c.dy / len) * tail;
  const glow = Math.sin(Math.PI * u);
  ctx.save();
  ctx.beginPath();
  ctx.rect(stage.x, stage.y, stage.w, stage.h);
  ctx.clip();
  const grad = ctx.createLinearGradient(hx, hy, tx, ty);
  grad.addColorStop(0, silver(0.95 * glow));
  grad.addColorStop(1, silver(0));
  ctx.strokeStyle = grad;
  ctx.lineWidth = 1.6;
  ctx.lineCap = 'round';
  ctx.beginPath();
  ctx.moveTo(hx, hy);
  ctx.lineTo(tx, ty);
  ctx.stroke();
  ctx.fillStyle = silver(glow);
  ctx.shadowColor = silver(0.9);
  ctx.shadowBlur = 10;
  ctx.beginPath();
  ctx.arc(hx, hy, 1.6, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
  return true;
}

export const pct = (x: number, digits = 0): string => `${(x * 100).toFixed(digits)}%`;

export const int = (x: number): string => Math.round(x).toLocaleString('en-US');

export const ms = (x: number): string => (x < 10 ? `${x.toFixed(1)} ms` : `${Math.round(x)} ms`);

/** A score or a weight, to `digits` places, in exponent form when very large or small. */
export const num = (x: number, digits = 4): string => {
  if (x === 0) return '0';
  const a = Math.abs(x);
  if (a >= 1000 || a < 1e-3) return x.toExponential(2);
  return x.toFixed(digits);
};

export const rank = (r: number): string => String(r + 1).padStart(2, '0');

export const price = (p: number | null): string => (p === null ? 'price n/a' : p === 0 ? 'Free' : `$${p.toFixed(2)}`);

export function list(names: string[]): string {
  if (names.length <= 1) return names.join('');
  if (names.length === 2) return `${names[0]} and ${names[1]}`;
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}

const GITHUB = 'https://github.com/robertgeraldsenasin/whyfinder';
export const source = (path: string): string => `${GITHUB}/blob/main/${path}`;
export const repo = GITHUB;

/** "Firaxis,Feral Interactive (Mac),Feral Interactive (Linux)" → "Firaxis, Feral Interactive". */
export function studio(raw: string | null): string {
  if (!raw) return '';
  const names = raw
    .split(',')
    .map((x) => x.replace(/\([^)]*\)/g, '').trim())
    .filter(Boolean);
  return [...new Set(names)].join(', ');
}

/** A game's header image on Steam's CDN (460 × 215): the address the catalogue gives, or Steam's
 * usual one for the game (ADR-0024). */
export function artUrl(game: { id: number; art?: string | null }): string {
  return game.art ? `https://${game.art}` : `https://cdn.akamai.steamstatic.com/steam/apps/${game.id}/header.jpg`;
}

/** Steam's usual address, the second try when the catalogue's one fails. */
export const usualArt = (id: number): string => `https://cdn.akamai.steamstatic.com/steam/apps/${id}/header.jpg`;

/**
 * Steam's review label for a share positive and a count (community-documented thresholds, stable for
 * years): fewer than ten reviews have none.
 */
export function steamLabel(positive: number | null | undefined, reviews: number | null | undefined): string | null {
  if (positive === null || positive === undefined || !reviews || reviews < 10) return null;
  const p = Math.round(positive * 100);
  if (p >= 80) return p >= 95 && reviews >= 500 ? 'Overwhelmingly Positive' : reviews >= 50 ? 'Very Positive' : 'Positive';
  if (p >= 70) return 'Mostly Positive';
  if (p >= 40) return 'Mixed';
  if (p >= 20) return 'Mostly Negative';
  return reviews >= 500 ? 'Overwhelmingly Negative' : reviews >= 50 ? 'Very Negative' : 'Negative';
}

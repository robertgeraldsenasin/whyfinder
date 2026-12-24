import { describe, expect, it } from 'vitest';
import { DEFAULTS, parseSaved } from './settings.svelte';

describe('saved settings', () => {
  it('are the defaults when nothing was saved, with dramatic effects on', () => {
    expect(parseSaved(null)).toEqual(DEFAULTS);
    expect(DEFAULTS.drama).toBe(true);
  });

  it('keep what was saved', () => {
    const saved = { palette: DEFAULTS.palette, sound: false, volume: 0.25, flashes: 'off', theme: 'light', drama: false };
    expect(parseSaved(JSON.stringify(saved))).toEqual(saved);
  });

  it('give older saves, from before the setting existed, the default for it', () => {
    const older = parseSaved(JSON.stringify({ sound: false, theme: 'dark' }));
    expect(older.drama).toBe(true);
    expect(older.sound).toBe(false);
    expect(older.theme).toBe('dark');
  });

  it('fall back, value by value, on anything odd', () => {
    const odd = parseSaved(JSON.stringify({ drama: 'yes', volume: 9, flashes: 'strobe', theme: 'sepia', sound: 1 }));
    expect(odd).toEqual(DEFAULTS);
    for (const text of ['not json', '[]', '42', '"on"', '']) expect(parseSaved(text)).toEqual(DEFAULTS);
  });
});

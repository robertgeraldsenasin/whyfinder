/** Viewer settings, kept in this browser only. */
import { migratePalette, type Palette } from './sky';

export type Flashes = 'full' | 'reduced' | 'off';
/** Light or dark (ADR-0024); System follows the device. */
export type Theme = 'system' | 'light' | 'dark';
export const THEMES: { id: Theme; name: string; description: string }[] = [
  { id: 'system', name: 'System', description: 'Light or dark, as your device is set.' },
  { id: 'light', name: 'Light', description: 'Paper by day, the sky a night window.' },
  { id: 'dark', name: 'Dark', description: 'The stage at night.' },
];

const KEY = 'whyfinder.settings.v1';

export interface Saved {
  palette: Palette;
  sound: boolean;
  volume: number;
  flashes: Flashes;
  theme: Theme;
  /** Dramatic effects (ADR-0027): the turning rete, the dome's iris, comets and sheen. */
  drama: boolean;
}

export const DEFAULTS: Saved = { palette: 'crimson-violet', sound: true, volume: 0.6, flashes: 'full', theme: 'system', drama: true };

/** What was saved, as far as it can be trusted: anything missing or odd falls back to its default. */
export function parseSaved(text: string | null): Saved {
  try {
    const raw = JSON.parse(text ?? 'null') as Partial<Saved> | null;
    if (!raw || typeof raw !== 'object') return { ...DEFAULTS };
    return {
      palette: migratePalette(raw.palette) ?? DEFAULTS.palette,
      sound: typeof raw.sound === 'boolean' ? raw.sound : DEFAULTS.sound,
      volume: typeof raw.volume === 'number' && raw.volume >= 0 && raw.volume <= 1 ? raw.volume : DEFAULTS.volume,
      flashes: (['full', 'reduced', 'off'] as const).includes(raw.flashes as Flashes) ? (raw.flashes as Flashes) : DEFAULTS.flashes,
      theme: (['system', 'light', 'dark'] as const).includes(raw.theme as Theme) ? (raw.theme as Theme) : DEFAULTS.theme,
      drama: typeof raw.drama === 'boolean' ? raw.drama : DEFAULTS.drama,
    };
  } catch {
    return { ...DEFAULTS };
  }
}

function read(): Saved {
  try {
    return parseSaved(localStorage.getItem(KEY));
  } catch {
    return { ...DEFAULTS };
  }
}

class Settings {
  palette = $state<Palette>(DEFAULTS.palette);
  sound = $state(DEFAULTS.sound);
  volume = $state(DEFAULTS.volume);
  flashes = $state<Flashes>(DEFAULTS.flashes);
  theme = $state<Theme>(DEFAULTS.theme);
  drama = $state(DEFAULTS.drama);
  /** The device asks for reduced motion: dramatic effects stay off whatever the setting says. */
  deviceStill = $state(typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches);
  /** What the device asks for, when the theme is System. */
  deviceLight = $state(typeof matchMedia === 'function' && matchMedia('(prefers-color-scheme: light)').matches);

  /** The theme in effect: light or dark. */
  get resolved(): 'light' | 'dark' {
    return this.theme === 'system' ? (this.deviceLight ? 'light' : 'dark') : this.theme;
  }

  /** Dramatic effects in effect: asked for, and the device does not ask for stillness. */
  get grand(): boolean {
    return this.drama && !this.deviceStill;
  }

  load(): void {
    Object.assign(this, read());
  }

  /** Put the theme and the effects in effect on the page (<html data-theme data-drama>), and the browser's bar colour. */
  apply(): void {
    const theme = this.resolved;
    document.documentElement.dataset.theme = theme;
    document.documentElement.dataset.drama = this.grand ? 'on' : 'off';
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'light' ? '#f3ebe2' : '#0b0710');
  }

  save(): void {
    try {
      const saved: Saved = { palette: this.palette, sound: this.sound, volume: this.volume, flashes: this.flashes, theme: this.theme, drama: this.drama };
      localStorage.setItem(KEY, JSON.stringify(saved));
    } catch {
      /* storage can be unavailable */
    }
  }
}

export const settings = new Settings();

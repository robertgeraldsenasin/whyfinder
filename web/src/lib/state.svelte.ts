/** App state (Svelte 5 runes). One instance, imported by every view. */
import { type CatalogueFile, expandGames } from '../engine/catalogue';
import type { Explained } from '../engine/engine';
import type { AskResult, Progress, ReadyInfo } from '../engine/protocol';
import type { ModelFile, Slice } from '../engine/types';
import { EngineClient } from './engine-client';
import { apiBase, askRemote } from './api';
import type { Evidence } from './evidence';
import { allowedMask, type Filters, merge, NO_FILTERS, parseQuery } from './query';
import { settings } from './settings.svelte';

export type View = 'discover' | 'hood' | 'architecture';

export interface SceneLine {
  from: number;
  to: number;
  share: number;
  kind: 'reason' | 'negative' | 'neighbor' | 'related';
  hub?: number;
}

/** What the atlas draws. Views set it; the atlas animates between scenes. */
export interface Scene {
  focus: number[];
  history: number[];
  picks: number[];
  selected: number | null;
  lines: SceneLine[];
  glow: Float32Array | null;
  hubs: number[];
  hubGlow: Map<number, number> | null;
  dim: number;
  key: string;
  /** Closeness of every game to your taste (NaN for yours); colours the whole sky. */
  closeness?: Float32Array | null;
  /** When this changes, the picks fall from the sky instead of appearing. */
  fall?: string | null;
}

export const emptyScene = (): Scene => ({
  focus: [],
  history: [],
  picks: [],
  selected: null,
  lines: [],
  glow: null,
  hubs: [],
  hubGlow: null,
  dim: 0,
  key: 'empty',
});

export interface HistoryItem {
  index: number;
  hours: number;
}

export function viewFromHash(hash: string): View {
  if (hash.startsWith('#/hood')) return 'hood';
  if (hash.startsWith('#/architecture')) return 'architecture';
  return 'discover';
}

class AppState {
  view = $state<View>('discover');
  reducedMotion = $state(false);
  /** Side by side (the sky between your hand and the pick) or stacked with tabs and a sheet. */
  wide = $state(true);
  slice = $state.raw<Slice | null>(null);
  model = $state.raw<ModelFile | null>(null);
  /** The served catalogue's manifest (ADR-0022), or null when the slice serves. */
  catalogue = $state.raw<CatalogueFile | null>(null);
  ready = $state.raw<ReadyInfo | null>(null);
  progress = $state.raw<Progress | null>(null);
  error = $state<string | null>(null);
  history = $state<HistoryItem[]>([]);
  result = $state.raw<Explained | null>(null);
  resultFor = $state('');
  running = $state(false);
  selected = $state(0);
  inspect = $state<number | null>(null);
  beta = $state(0.5);
  theta = $state(2);
  stage = $state(0);
  scene = $state.raw<Scene>(emptyScene());
  /** How many picks have landed in the current starfall (all of them when it is over). */
  landed = $state(0);
  falling = $state(false);
  /** The deal has the stage (ADR-0024): from "Find" until the Ace's confetti has fallen, the sky takes
   * the screen on a phone, and by day its window opens to the whole page. */
  show = $state(false);
  /** Ask the atlas to finish the starfall at once. */
  skipFall = $state(0);
  /** Ask the atlas to move its camera (the sky's zoom buttons); `seq` makes each press new. */
  skyCommand = $state.raw<{ kind: 'in' | 'out' | 'fit'; seq: number } | null>(null);
  evidence = $state.raw<Evidence | null>(null);
  /** A running API to ask for its own sentences (`?api=`, live mode); null in the static demo. */
  api = $state<string | null>(null);
  /** The ask box's answer (ADR-0023), and whether one is on its way. */
  asked = $state.raw<AskResult | null>(null);
  asking = $state(false);
  /** The hosted API the ask box tries first (set at build time), before answering in the browser. */
  askApi: string | null = (import.meta.env.VITE_WHYFINDER_API as string | undefined)?.replace(/\/+$/, '') || null;
  /** Filters from a described query (FR-18, FR-23) and the words it could not place. */
  filters = $state.raw<Filters>(NO_FILTERS);
  unresolved = $state.raw<string[]>([]);
  verified = $state.raw<{ cB: number; cPi: number; seconds: number; cBModel: number; cPiModel: number } | null>(null);
  client: EngineClient | null = null;

  get historyKey(): string {
    return this.history.map((h) => `${h.index}:${h.hours}`).join(',') + `|${this.beta}|${this.theta}|${JSON.stringify(this.filters)}`;
  }

  /** Read a description: anchors join your sky, filters are added, unknown words are kept to show. */
  describe(text: string): { added: number; filters: number } {
    const games = this.slice?.games ?? [];
    const q = parseQuery(text, games);
    let added = 0;
    for (const i of q.anchors) {
      if (!this.history.some((h) => h.index === i) && this.history.length < 12) {
        this.add(i);
        added++;
      }
    }
    this.filters = merge(this.filters, q.filters);
    this.unresolved = q.unresolved;
    return { added, filters: q.filters.tags.length + (q.filters.maxPrice !== null ? 1 : 0) + (q.filters.yearMin !== null || q.filters.yearMax !== null ? 1 : 0) };
  }

  /** Ask in your own words (ADR-0023): the hosted API when there is one (BM25 + LSA, and maybe a
   * model's wording, checked), otherwise, or if it does not answer, BM25 in the browser. Both fuse
   * the words with the taste of your sky. */
  async ask(question: string): Promise<void> {
    if (!this.client || !question.trim()) return;
    this.asking = true;
    const games = this.slice?.games ?? [];
    const allowed = allowedMask(games, this.filters);
    const history: [number, number][] = this.history.map((h) => [h.index, h.hours]);
    const api = this.api ?? this.askApi;
    try {
      if (api) {
        try {
          const index = new Map(games.map((g, i) => [g.id, i]));
          const r = await askRemote(api, question, this.history.map((h) => String(games[h.index].id)));
          const picks = r.picks
            .filter((p) => index.has(Number(p.game_id)))
            .map((p) => ({
              game: index.get(Number(p.game_id))!,
              sentence: p.sentence,
              matches: p.matched.map((m) => ({ term: m.term, fields: m.fields })),
              reasons: p.reasons.filter((x) => index.has(Number(x.game_id))).map((x) => [index.get(Number(x.game_id))!, x.share] as [number, number]),
              isNew: p.newer_than_play_data,
              writtenBy: p.written_by,
            }));
          this.asked = { question, picks, retrieval: r.retrieval, where: 'api' };
          return;
        } catch {
          // Asleep, down or unreachable: answer here instead.
        }
      }
      this.asked = await this.client.ask(question, history, allowed);
    } catch (error) {
      this.error = error instanceof Error ? error.message : String(error);
    } finally {
      this.asking = false;
    }
  }

  removeFilter(kind: 'tag' | 'price' | 'year', tag?: string): void {
    const f = this.filters;
    if (kind === 'tag') this.filters = { ...f, tags: f.tags.filter((t) => t !== tag) };
    else if (kind === 'price') this.filters = { ...f, maxPrice: null };
    else this.filters = { ...f, yearMin: null, yearMax: null };
  }

  get stale(): boolean {
    return this.result !== null && this.resultFor !== this.historyKey;
  }

  go(view: View): void {
    const hash = view === 'discover' ? '#/' : `#/${view}`;
    if (location.hash !== hash) history.pushState(null, '', hash);
    this.view = view;
  }

  async load(base: string): Promise<void> {
    settings.load();
    this.api = apiBase(location.search);
    try {
      const catalogueBase = `${base}data/catalogue/`;
      const [slice, model, catalogue] = await Promise.all([
        fetch(`${base}data/demo-slice.json`).then((r) => r.json() as Promise<Slice>),
        fetch(`${base}data/model.json`).then((r) => r.json() as Promise<ModelFile>),
        // The served catalogue (ADR-0022) is optional: without it the slice serves, as before.
        fetch(`${catalogueBase}catalogue.json`)
          .then((r) => (r.ok && (r.headers.get('content-type') ?? '').includes('json') ? (r.json() as Promise<CatalogueFile>) : null))
          .catch(() => null),
      ]);
      this.catalogue = catalogue;
      // Every index in the app is an index into the games served: the catalogue's when there is one.
      this.slice = catalogue
        ? { ...slice, source: catalogue.source, split: catalogue.split, users: catalogue.users, games: expandGames(catalogue) }
        : slice;
      this.model = catalogue ? { ...model, params: catalogue.params, cB: catalogue.cB, cPi: catalogue.cPi } : model;
      this.beta = this.model.params.beta;
      this.theta = this.model.params.theta;
      this.client = new EngineClient();
      this.ready = await this.client.init(
        slice,
        model,
        catalogue ? { file: catalogue, base: new URL(catalogueBase, location.href).href } : null,
        (p) => (this.progress = p),
      );
      this.progress = null;
      // Review evidence is optional: the demo works without it.
      fetch(`${base}data/reviews.json`)
        .then((r) => (r.ok ? (r.json() as Promise<Evidence>) : null))
        .then((ev) => (this.evidence = ev))
        .catch(() => (this.evidence = null));
    } catch (error) {
      this.error = error instanceof Error ? error.message : String(error);
    }
  }

  add(index: number, hours = 20): void {
    if (this.history.some((h) => h.index === index) || this.history.length >= 12) return;
    this.history = [...this.history, { index, hours }];
  }

  remove(index: number): void {
    this.history = this.history.filter((h) => h.index !== index);
    if (this.history.length === 0) {
      this.result = null;
      this.filters = NO_FILTERS;
      this.unresolved = [];
    }
  }

  setHours(index: number, hours: number): void {
    this.history = this.history.map((h) => (h.index === index ? { ...h, hours } : h));
  }

  async find(): Promise<void> {
    if (!this.client || this.history.length === 0) return;
    this.running = true;
    const key = this.historyKey;
    try {
      const result = await this.client.explain(
        this.history.map((h) => [h.index, h.hours]),
        this.beta,
        this.theta,
        allowedMask(this.slice?.games ?? [], this.filters),
      );
      const sameGames = this.resultFor.split('|')[0] === key.split('|')[0];
      this.result = result;
      this.resultFor = key;
      this.selected = sameGames ? Math.min(this.selected, result.picks.length - 1) : 0;
    } catch (error) {
      this.error = error instanceof Error ? error.message : String(error);
    } finally {
      this.running = false;
    }
  }

  async verify(): Promise<void> {
    if (!this.client || this.verified) return;
    this.verified = await this.client.verify((p) => (this.progress = p));
    this.progress = null;
  }
}

export const app = new AppState();

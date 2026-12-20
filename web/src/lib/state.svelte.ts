/** App state (Svelte 5 runes). One instance, imported by every view. */
import { type CatalogueFile, expandGames } from '../engine/catalogue';
import type { Explained } from '../engine/engine';
import type { AskResult, Progress, ReadyInfo } from '../engine/protocol';
import type { ModelFile, Slice } from '../engine/types';
import { fetchJson } from '../engine/fetch';
import { EngineClient } from './engine-client';
import { apiBase, askRemote } from './api';
import type { Evidence } from './evidence';
import { type Memory, readMemory, readShare, shareUrl, withoutShare, writeMemory } from './memory';
import { allowedMask, type Filters, merge, NO_FILTERS, parseQuery } from './query';
import { settings } from './settings.svelte';
import { toasts } from './toast.svelte';

/** What went wrong, in a sentence. */
const reason = (error: unknown): string => (error instanceof Error ? error.message : String(error));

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
  /** Feedback on picks (#122): games you hid ("Not for me"), games you saved for later (both kept in
   * this browser), and the picks of hands you passed on with "Deal another hand" (this visit only). */
  hidden = $state.raw<number[]>([]);
  saved = $state.raw<number[]>([]);
  passed = $state.raw<number[]>([]);
  /** Deal without the show: a returning visitor's hand, a re-deal after hiding a pick. */
  quietDeal = $state(false);
  /** Memory is written only once it has been read, so a slow start cannot wipe it. */
  remembering = false;
  unresolved = $state.raw<string[]>([]);
  verified = $state.raw<{ cB: number; cPi: number; seconds: number; cBModel: number; cPiModel: number } | null>(null);
  client: EngineClient | null = null;

  get historyKey(): string {
    return (
      this.history.map((h) => `${h.index}:${h.hours}`).join(',') +
      `|${this.beta}|${this.theta}|${JSON.stringify(this.filters)}|${this.hidden.join(',')}|${this.passed.join(',')}`
    );
  }

  /** The games a hand may hold: the filters, less what you hid or passed on (null: all of them). */
  allowed(): boolean[] | null {
    const games = this.slice?.games ?? [];
    const mask = allowedMask(games, this.filters);
    if (!this.hidden.length && !this.passed.length) return mask;
    const out = mask ?? games.map(() => true);
    for (const i of [...this.hidden, ...this.passed]) if (i < out.length) out[i] = false;
    return out;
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
    const allowed = this.allowed();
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
      // The page stays as it was: say what went wrong, and offer to ask again (#124).
      toasts.show(`That question could not be answered: ${reason(error)}`, { label: 'Ask again', run: () => void this.ask(question) });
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
        fetchJson<Slice>(`${base}data/demo-slice.json`),
        fetchJson<ModelFile>(`${base}data/model.json`),
        // The served catalogue (ADR-0022) is optional: without it the slice serves, as before.
        fetchJson<CatalogueFile>(`${catalogueBase}catalogue.json`).catch(() => null),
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
      // A shared link's sky, or the one this browser remembers (#122).
      this.recall();
      // Review evidence is optional: the demo works without it.
      fetch(`${base}data/reviews.json`)
        .then((r) => (r.ok ? (r.json() as Promise<Evidence>) : null))
        .then((ev) => (this.evidence = ev))
        .catch(() => (this.evidence = null));
    } catch (error) {
      this.error = reason(error);
    }
  }

  add(index: number, hours = 20): void {
    if (this.history.some((h) => h.index === index) || this.history.length >= 12) return;
    this.history = [...this.history, { index, hours }];
  }

  remove(index: number): void {
    const at = this.history.findIndex((h) => h.index === index);
    if (at < 0) return;
    const item = this.history[at];
    const before = this.snapshot();
    this.history = this.history.filter((h) => h.index !== index);
    if (this.history.length === 0) {
      this.result = null;
      this.filters = NO_FILTERS;
      this.unresolved = [];
      this.passed = [];
    }
    toasts.show(`Removed ${this.title(item.index)}.`, { label: 'Undo', run: () => this.restoreSnapshot(before) });
  }

  title(index: number): string {
    return this.slice?.games[index]?.title ?? 'that game';
  }

  /** Not for me: the pick leaves this hand and is never dealt again here, until you show it again. */
  hide(index: number): void {
    if (this.hidden.includes(index)) return;
    this.hidden = [...this.hidden, index];
    toasts.show(`${this.title(index)} won't be dealt again.`, { label: 'Undo', run: () => this.unhide(index) });
    if (this.result) void this.find({ quiet: true });
  }

  unhide(index: number): void {
    if (!this.hidden.includes(index)) return;
    this.hidden = this.hidden.filter((i) => i !== index);
    if (this.result) void this.find({ quiet: true });
  }

  /** Save for later, or take it off the list. */
  toggleSave(index: number): void {
    const on = !this.saved.includes(index);
    this.saved = on ? [...this.saved, index] : this.saved.filter((i) => i !== index);
    toasts.show(on ? `${this.title(index)} saved for later, in Your sky.` : `${this.title(index)} taken off your saved list.`, {
      label: 'Undo',
      run: () => this.toggleSave(index),
    });
  }

  /** I've played it: the pick joins your sky; the hand updates when you ask for it. */
  played(index: number): void {
    if (this.history.some((h) => h.index === index)) return;
    if (this.history.length >= 12) {
      toasts.show('Your sky is full: twelve games. Remove one to add another.');
      return;
    }
    this.add(index);
    toasts.show(`${this.title(index)} joined your sky.`, { label: 'Deal the new hand', run: () => void this.find() });
  }

  /** Deal another hand: ten new picks, the ones shown now passed on for this visit. */
  async anotherHand(): Promise<void> {
    if (!this.result) return;
    this.passed = [...this.passed, ...this.result.picks.filter((p) => !this.passed.includes(p))];
    await this.find();
  }

  /** Back to the first hand: nothing passed on. */
  async firstHand(): Promise<void> {
    this.passed = [];
    await this.find();
  }

  /** Start over from the title screen; your saved and hidden games stay. */
  startOver(): void {
    const before = this.snapshot();
    this.history = [];
    this.result = null;
    this.filters = NO_FILTERS;
    this.unresolved = [];
    this.passed = [];
    this.asked = null;
    toasts.show('Your sky is empty again.', { label: 'Undo', run: () => this.restoreSnapshot(before) });
  }

  private snapshot() {
    return { history: this.history, filters: this.filters, passed: this.passed, result: this.result, resultFor: this.resultFor, selected: this.selected };
  }

  private restoreSnapshot(s: ReturnType<AppState['snapshot']>): void {
    this.history = s.history;
    this.filters = s.filters;
    this.passed = s.passed;
    // The same sky as before: its hand comes back as it was, without a new deal.
    this.result = s.result;
    this.resultFor = s.resultFor;
    this.selected = s.selected;
    this.quietDeal = true;
  }

  /** Remember the sky in this browser (#122), by Steam ID. */
  remember(): void {
    const games = this.slice?.games;
    if (!this.remembering || !games) return;
    const id = (i: number) => games[i]?.id;
    writeMemory({
      sky: this.history.map((h) => [id(h.index), h.hours] as [number, number]).filter(([g]) => g),
      filters: this.filters,
      hidden: this.hidden.map(id).filter(Boolean),
      saved: this.saved.map(id).filter(Boolean),
    });
  }

  /** On arrival: a shared link's sky, or the one this browser remembers; then its hand, at once. */
  recall(): void {
    const games = this.slice?.games;
    if (!games) return;
    const index = new Map(games.map((g, i) => [g.id, i]));
    const ids = (list: number[]) => list.map((g) => index.get(g)).filter((i): i is number => i !== undefined);
    const memory = readMemory();
    const shared = readShare(location.search);
    if (memory) {
      this.hidden = ids(memory.hidden);
      this.saved = ids(memory.saved);
    }
    const use = (m: Pick<Memory, 'sky' | 'filters'>) => {
      this.history = m.sky.filter(([g]) => index.has(g)).map(([g, hours]) => ({ index: index.get(g)!, hours }));
      this.filters = m.filters;
    };
    if (shared) {
      history.replaceState(history.state, '', withoutShare(location.href));
      const before = memory;
      use(shared);
      const missing = shared.sky.length - this.history.length;
      toasts.show(
        `You opened a shared sky of ${this.history.length} ${this.history.length === 1 ? 'game' : 'games'}${missing ? ` (${missing} not in this catalogue)` : ''}.`,
        before?.sky.length
          ? {
              label: 'Back to mine',
              run: () => {
                use(before);
                if (this.history.length) void this.find({ quiet: true });
                else this.result = null;
              },
            }
          : undefined,
      );
    } else if (memory) use(memory);
    this.remembering = true;
    if (this.history.length) void this.find({ quiet: true });
  }

  /** The link that opens your sky and filters anywhere. */
  shareLink(): string {
    const games = this.slice?.games ?? [];
    const page = `${location.origin}${location.pathname}`;
    return shareUrl(page, this.history.map((h) => [games[h.index].id, h.hours]), this.filters);
  }

  setHours(index: number, hours: number): void {
    this.history = this.history.map((h) => (h.index === index ? { ...h, hours } : h));
  }

  async find(opts: { quiet?: boolean } = {}): Promise<void> {
    if (!this.client || this.history.length === 0) return;
    this.quietDeal = !!opts.quiet;
    this.running = true;
    const key = this.historyKey;
    try {
      const result = await this.client.explain(
        this.history.map((h) => [h.index, h.hours]),
        this.beta,
        this.theta,
        this.allowed(),
      );
      const sameGames = this.resultFor.split('|')[0] === key.split('|')[0];
      this.result = result;
      this.resultFor = key;
      this.selected = sameGames ? Math.min(this.selected, result.picks.length - 1) : 0;
    } catch (error) {
      // The last hand stays, marked out of date: say why, and offer to deal again (#124).
      toasts.show(`The hand could not be dealt: ${reason(error)}`, { label: 'Try again', run: () => void this.find() });
    } finally {
      this.running = false;
    }
  }

  async verify(): Promise<void> {
    if (!this.client || this.verified) return;
    try {
      this.verified = await this.client.verify((p) => (this.progress = p));
    } catch (error) {
      toasts.show(`The check could not finish: ${reason(error)}`, { label: 'Try again', run: () => void this.verify() });
    } finally {
      this.progress = null;
    }
  }
}

export const app = new AppState();

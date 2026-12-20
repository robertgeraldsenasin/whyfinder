<script lang="ts">
  import { untrack } from 'svelte';
  import { PIPS } from '../cards';
  import AskResults from '../components/AskResults.svelte';
  import FilterChips from '../components/FilterChips.svelte';
  import FilterPanel from '../components/FilterPanel.svelte';
  import GameArt from '../components/GameArt.svelte';
  import HandList from '../components/HandList.svelte';
  import OmniBox from '../components/OmniBox.svelte';
  import PickDetail from '../components/PickDetail.svelte';
  import PickSheet from '../components/PickSheet.svelte';
  import SkyControls from '../components/SkyControls.svelte';
  import SkyTray from '../components/SkyTray.svelte';
  import Wordmark from '../components/Wordmark.svelte';
  import * as sfx from '../sfx';
  import { closeness as closenessOf } from '../sky';
  import { app, type SceneLine } from '../state.svelte';

  const games = $derived(app.slice?.games ?? []);
  const latest = $derived(games.reduce((y, g) => Math.max(y, g.year ?? 0), 0));
  // A changed sky keeps its hand on screen, marked out of date, until you update it (#122).
  const result = $derived(app.result);
  const closeness = $derived(result ? closenessOf(result.scores, result.history.map(([j]) => j)) : null);
  const landedAll = $derived(!!result && app.landed >= result.picks.length);

  const PRESETS: [string, string[], number[]][] = [
    ['Puzzles and stories', ['Portal 2', 'Undertale', 'The Stanley Parable'], [40, 12, 3]],
    ['Survival crews', ['Rust', 'DayZ', 'Arma 3'], [300, 120, 80]],
    ['Roguelike runs', ['FTL: Faster Than Light', 'The Binding of Isaac', 'XCOM: Enemy Unknown'], [60, 90, 45]],
    ['Grand strategy', ["Sid Meier's Civilization® V", 'Stellaris', 'Mount & Blade: Warband'], [400, 60, 90]],
  ];
  const presets = $derived(
    PRESETS.map(([name, titles, hours]) => ({
      name,
      items: titles.map((t, k) => ({ index: games.findIndex((g) => g.title === t), hours: hours[k] })).filter((x) => x.index >= 0),
    })).filter((p) => p.items.length >= 2),
  );

  function usePreset(items: { index: number; hours: number }[]): void {
    sfx.unlock();
    app.history = items.map((x) => ({ ...x }));
    void app.find();
  }

  // Stacked layouts (ADR-0024): tabs under a band of sky, and the pick in a sheet.
  type Tab = 'hand' | 'map' | 'sky';
  let tab = $state<Tab>('sky');
  let sheet = $state(false);
  const tabs = $derived<[Tab, string, string][]>(
    app.wide
      ? [
          ['hand', 'Your hand', result ? `${result.picks.length}` : ''],
          ['sky', 'Your sky', `${app.history.length}`],
        ]
      : [
          ['hand', 'Your hand', result ? `${result.picks.length}` : ''],
          ['map', 'Star map', ''],
          ['sky', 'Your sky', `${app.history.length}`],
        ],
  );
  const shown = $derived<Tab>(app.wide && tab === 'map' ? 'hand' : tab);
  const findLabel = $derived(
    app.running ? 'Shuffling the deck' : app.result && !app.stale ? 'Your picks are up to date' : app.result ? 'Update my picks' : 'Find my next game',
  );
  const canFind = $derived(!app.running && !!app.ready && app.history.length > 0 && (!app.result || app.stale));

  // New picks, or an answer to a question, are shown in Your hand (unless the map is open).
  $effect(() => {
    const news = [app.result, app.asked, app.asking];
    if (news.some(Boolean)) untrack(() => tab !== 'map' && (tab = 'hand'));
  });
  // The pick's sheet closes when a new hand is dealt or the layout goes side by side; on a phone
  // the new Ace's card turns over in it once the show is over, as it does beside the sky.
  let ace = $state(false);
  $effect(() => {
    void app.result;
    void app.wide;
    untrack(() => {
      sheet = false;
      ace = !!app.result?.picks.length && !app.wide && !app.quietDeal;
    });
  });
  $effect(() => {
    if (!ace || app.show || !landedAll || app.wide || app.view !== 'discover') return;
    const t = setTimeout(() => {
      ace = false;
      sheet = true;
    }, ACE_DELAY);
    return () => clearTimeout(t);
  });

  // The show (ADR-0024): from Find until the Ace's confetti has fallen, the deal has the stage. On a
  // phone the sky takes the screen below the header; by day its window opens to the whole page.
  // Skip ends it at once; with reduced motion there is no show, and the cards appear in place.
  const SHOW_TAIL = 2600;
  const ACE_DELAY = 650;
  let tail = 0;
  let showTop = $state(0);
  $effect(() => {
    const busy = !app.reducedMotion && !app.quietDeal && (app.running || app.falling);
    untrack(() => {
      clearTimeout(tail);
      if (busy && !app.show) {
        if (!app.wide) window.scrollTo({ top: 0, behavior: 'instant' });
        showTop = Math.max(0, Math.round(document.querySelector('header')?.getBoundingClientRect().bottom ?? 0));
        app.show = true;
      } else if (!busy && app.show) tail = window.setTimeout(endShow, SHOW_TAIL);
    });
  });
  let skips = app.skipFall;
  $effect(() => {
    if (app.skipFall === skips) return;
    skips = app.skipFall;
    untrack(() => {
      clearTimeout(tail);
      if (app.show) endShow();
    });
  });
  $effect(() => () => {
    clearTimeout(tail);
    app.show = false;
  });

  function endShow(): void {
    app.show = false;
    // The band is back to its size: frame the picks in it again.
    requestAnimationFrame(() => requestAnimationFrame(() => (app.skyCommand = { kind: 'fit', seq: (app.skyCommand?.seq ?? 0) + 1 })));
  }

  function choose(next: Tab): void {
    if (next === tab) return;
    tab = next;
    sfx.select();
    // The band changed shape: frame what matters again once it has.
    requestAnimationFrame(() => (app.skyCommand = { kind: 'fit', seq: (app.skyCommand?.seq ?? 0) + 1 }));
  }

  function onTabKey(e: KeyboardEvent): void {
    const ids = tabs.map(([t]) => t);
    const k = ids.indexOf(shown);
    const next = e.key === 'ArrowRight' ? ids[(k + 1) % ids.length] : e.key === 'ArrowLeft' ? ids[(k - 1 + ids.length) % ids.length] : null;
    if (!next) return;
    e.preventDefault();
    choose(next);
    document.getElementById(`tab-${next}`)?.focus();
  }

  function find(): void {
    sfx.unlock();
    void app.find();
  }

  // What the sky draws in Discover: your stars, the picks, and the reasons for the selected pick.
  $effect(() => {
    const history = app.history.map((h) => h.index);
    if (!result) {
      // The ask box's answers light up and the camera frames them with your games (ADR-0023).
      const asked = app.asked?.picks.map((p) => p.game) ?? [];
      let glow: Float32Array | null = null;
      if (asked.length) {
        glow = new Float32Array(games.length);
        asked.forEach((g, k) => (glow![g] = 1 - k * 0.06));
      }
      app.scene = {
        focus: [...history, ...asked],
        history,
        picks: [],
        selected: null,
        lines: [],
        glow,
        hubs: [],
        hubGlow: null,
        dim: asked.length ? 0.35 : 0,
        key: `discover:${history.join(',')}:${asked.join(',')}`,
        closeness: null,
        fall: null,
      };
      return;
    }
    const e = result.explanations[app.selected];
    const total = e.attributions.reduce((s, a) => s + Math.abs(a.total), 0) || 1;
    const lines: SceneLine[] = e.attributions.map((a) => ({
      from: a.game,
      to: e.pick,
      share: Math.abs(a.total) / total,
      kind: a.total < 0 ? 'negative' : 'reason',
    }));
    const related = e.paths.find((p) => p.via !== null);
    if (related) lines.push({ from: related.source, to: related.target, share: 0, kind: 'related', hub: related.via! });
    app.scene = {
      focus: [...result.history.map(([j]) => j), ...result.picks],
      history: result.history.map(([j]) => j),
      picks: result.picks,
      selected: e.pick,
      lines,
      glow: null,
      hubs: related ? [related.via!] : [],
      hubGlow: null,
      dim: 0.2,
      key: `discover:${app.resultFor}:${app.selected}`,
      closeness,
      fall: result.picks.join(','),
    };
  });
</script>

{#if !app.history.length}
  <div class="title">
    <div class="sky" data-stage></div>
    <div class="hero night">
      <h1 class="lockup">
        <span class="halo" aria-hidden="true"></span>
        <Wordmark size="var(--lockup)" ribbon="Find your next game. Know why." />
      </h1>
      <p class="lead">
        <strong>Name the games you love.</strong> Ten picks are dealt into your sky from {app.catalogue
          ? `${games.length.toLocaleString('en-US')} Steam games, releases up to ${latest},`
          : `Steam's ${games.length ? `${games.length.toLocaleString('en-US')} ` : ''}most-played games,`} and every
        one shows its hand: the exact reasons, and what players say.
      </p>
      <div class="entry">
        <OmniBox size="hero" deal />
        <p class="how">Pick a game from the list to add it, or say what you want and press Ask: <q>cozy farming with friends, under $20</q>.</p>
        <AskResults bounded />
      </div>
      <div class="presets">
        <p id="start-from">Or start from someone else's hand</p>
        <ul class="fan" aria-labelledby="start-from">
          {#each presets as p, k (p.name)}
            <li style:--k={k - (presets.length - 1) / 2}>
              <button class="preset on-bone" disabled={!app.ready} onclick={() => usePreset(p.items)}>
                <span class="thumbs" aria-hidden="true">
                  {#each p.items as x, j (x.index)}
                    <span class="thumb" style:--j={j - (p.items.length - 1) / 2}><GameArt game={games[x.index]} eager /></span>
                  {/each}
                </span>
                <span class="pname display">{p.name}</span>
                <span class="rule" aria-hidden="true"></span>
                <span class="ptitles">{p.items.map((x) => games[x.index].title).join(', ')}</span>
                <svg class="corner br" viewBox="0 0 24 24" aria-hidden="true"><path d={PIPS.star} /></svg>
              </button>
            </li>
          {/each}
        </ul>
      </div>
    </div>
  </div>
{:else}
  <div
    class="discover"
    class:wide={app.wide}
    class:has-detail={!!result && app.wide}
    class:map={shown === 'map'}
    class:show={app.show}
    style:--show-top={`${showTop}px`}
  >
    <div class="command">
      <div class="omni-wrap"><OmniBox /></div>
      <button class="btn primary find" class:quiet={!canFind && !!app.result} disabled={!canFind} onclick={find}>{findLabel}</button>
      <div class="chips"><FilterPanel /><FilterChips /></div>
    </div>

    <div class="tabs" role="tablist" aria-label="Discover" tabindex="-1">
      {#each tabs as [id, label, badge] (id)}
        <button
          id={`tab-${id}`}
          role="tab"
          aria-selected={shown === id}
          aria-controls={`panel-${id}`}
          tabindex={shown === id ? 0 : -1}
          onclick={() => choose(id)}
          onkeydown={onTabKey}
        >
          {label}{#if badge}<span class="badge">{badge}</span>{/if}
        </button>
      {/each}
    </div>

    <div class="stage night" class:big={shown === 'map'} data-stage>
      <SkyControls />
      {#if app.falling}
        <button class="btn primary skip" onclick={() => app.skipFall++}>Skip</button>
      {/if}
      {#if !result && !app.running && shown !== 'map'}
        <p class="hint">
          {app.history.length === 1 ? 'One star in your sky. Add two or three more for a sharper hand, or find your next game now.' : 'Your cast is ready. Press Find my next game and ten cards are dealt.'}
        </p>
      {/if}
    </div>

    <div class="left">
      {#if shown === 'hand'}
        <div class="panel-body" id="panel-hand" role="tabpanel" aria-labelledby="tab-hand">
          <AskResults />
          {#if result}
            <HandList {closeness} onopen={() => (sheet = !app.wide && landedAll)} />
          {:else if !app.asked && !app.asking}
            <div class="empty">
              <p>No hand yet. {app.running ? 'Shuffling the deck…' : 'Press Find my next game and ten cards are dealt into the sky.'}</p>
            </div>
          {/if}
        </div>
      {:else if shown === 'map'}
        <div class="panel-body" id="panel-map" role="tabpanel" aria-labelledby="tab-map">
          <p class="map-note">Drag to look around, pinch or use + and − to zoom. Tap a star to see the game.</p>
        </div>
      {:else}
        <div class="panel-body" id="panel-sky" role="tabpanel" aria-labelledby="tab-sky">
          <SkyTray />
        </div>
      {/if}
    </div>

    {#if result && app.wide}
      <div class="right">
        {#if landedAll}
          <PickDetail {closeness} />
        {/if}
      </div>
    {/if}
  </div>
  {#if sheet && result && landedAll && !app.wide}
    <PickSheet onclose={() => (sheet = false)}>
      <PickDetail {closeness} />
    </PickSheet>
  {/if}
{/if}

<style>
  /* ---------- The title screen: a poster on the stage ---------- */
  .title {
    position: relative;
    z-index: 2;
    min-height: calc(100dvh - 68px);
    display: grid;
    /* Never wider than the screen, even before the poster's font arrives: a phone would widen its
       page to fit, and the sky with it. */
    grid-template-columns: minmax(0, 1fr);
    overflow-x: clip;
    justify-items: center;
    align-content: center;
    padding: var(--space-2) var(--space-5) var(--space-6);
    text-align: center;
    pointer-events: none;
  }
  /* A pool of dark behind the words, so stars never sit under text (and the words are read against
     the night, not the paper around the window). */
  .sky {
    position: absolute;
    inset: 0;
    overflow: hidden;
    background: radial-gradient(min(1120px, 130vw) 780px at 50% 47%, rgb(11 7 16 / 0.86), rgb(11 7 16 / 0.55) 31%, transparent 50%);
  }
  :global([data-theme='light']) .sky {
    inset: 0 var(--space-3) var(--space-3);
    border-radius: 24px;
  }
  .hero {
    position: relative;
    pointer-events: auto;
    width: min(760px, 100%);
    display: flex;
    flex-direction: column;
    align-items: center;
    color: var(--text);
    animation: curtain 900ms var(--ease-out);
  }
  @keyframes curtain {
    from {
      opacity: 0;
      transform: translateY(18px) scale(0.98);
    }
    to {
      opacity: 1;
      transform: none;
    }
  }
  .lockup {
    --lockup: clamp(60px, 9vw, 120px);
    position: relative;
    max-width: 100%;
  }
  .halo {
    position: absolute;
    z-index: -1;
    left: 2%;
    top: -22%;
    width: 46%;
    height: 112%;
    color: var(--crimson-hot);
    opacity: 0.34;
    background-image: var(--halftone);
    background-size: 10px 10px;
    -webkit-mask: radial-gradient(closest-side, #000 20%, transparent);
    mask: radial-gradient(closest-side, #000 20%, transparent);
  }
  .lead {
    max-width: 56ch;
    margin: var(--space-5) auto 0;
    color: var(--muted);
    font-size: 19px;
    line-height: 1.55;
  }
  .lead strong {
    color: var(--text);
    font-weight: 600;
  }
  .entry {
    width: min(640px, 100%);
    margin-top: var(--space-6);
    display: flex;
    flex-direction: column;
    gap: var(--space-2);
  }
  .how {
    margin: 4px 0 0;
    font-size: var(--text-sm);
    color: var(--muted);
    text-align: left;
  }
  .how q {
    color: var(--text);
  }
  .presets {
    width: 100%;
  }
  .presets p {
    margin: var(--space-6) 0 var(--space-3);
    font-size: 15px;
    color: var(--muted);
  }
  .fan {
    list-style: none;
    margin: 0;
    padding: 0 0 var(--space-4);
    display: flex;
    justify-content: center;
  }
  .fan li {
    position: relative;
    margin: 0 -4px;
  }
  .fan li:hover,
  .fan li:focus-within {
    z-index: 5;
  }
  .preset {
    position: relative;
    width: 176px;
    height: 228px;
    display: flex;
    flex-direction: column;
    justify-content: flex-start;
    gap: 8px;
    padding: 16px 16px 22px;
    border: 0;
    border-radius: 10px;
    text-align: center;
    cursor: pointer;
    box-shadow:
      0 1px 0 1px rgb(0 0 0 / 0.3),
      0 18px 30px -12px rgb(0 0 0 / 0.85);
    transform: rotate(calc(var(--k) * 6deg)) translateY(calc(var(--k) * var(--k) * 8px));
    transition:
      transform 240ms var(--ease-pop),
      box-shadow 240ms var(--ease-out);
  }
  .preset::before {
    content: '';
    position: absolute;
    inset: 7px;
    border: 1px solid rgb(26 14 24 / 0.22);
    border-radius: 6px;
    pointer-events: none;
  }
  .preset:hover:not([disabled]),
  .preset:focus-visible {
    transform: rotate(0) translateY(-18px) scale(1.04);
    box-shadow:
      0 0 0 3px var(--crimson),
      0 26px 40px -12px rgb(0 0 0 / 0.9);
  }
  .preset[disabled] {
    cursor: progress;
    filter: saturate(0.6) brightness(0.85);
  }
  /* The hand's three games, fanned like cards at the top of the card. */
  .thumbs {
    position: relative;
    height: 62px;
    margin: 2px 0 6px;
  }
  .thumb {
    position: absolute;
    left: 50%;
    top: 6px;
    width: 84px;
    margin-left: -42px;
    transform: translateX(calc(var(--j) * 36px)) rotate(calc(var(--j) * 7deg)) translateY(calc(var(--j) * var(--j) * 4px));
    box-shadow: 0 6px 12px -6px rgb(26 14 24 / 0.7);
    border: 2px solid var(--bone);
  }
  .corner {
    position: absolute;
    width: 12px;
    height: 12px;
    fill: var(--crimson);
  }
  .br {
    right: 14px;
    bottom: 14px;
  }
  .pname {
    font-size: 21px;
    line-height: 1.1;
  }
  .rule {
    flex: none;
    width: 34px;
    height: 2px;
    margin: 0 auto;
    background: var(--crimson);
  }
  .ptitles {
    font-size: var(--text-xs);
    line-height: 1.35;
    color: var(--on-bone-muted);
  }

  /* ---------- Discover: stacked (phones, tablets) ---------- */
  .discover {
    position: relative;
    z-index: 2;
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
    padding: 0 var(--space-3) var(--space-6);
    pointer-events: none;
  }
  .command,
  .tabs,
  .left,
  .right {
    pointer-events: auto;
  }
  .command {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: var(--space-2);
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px var(--space-3);
  }
  .find {
    padding: 13px 18px 11px;
    font-size: 16px;
  }
  /* Up to date: nothing to do, so the button steps back (and leaves a phone's screen). */
  .find.quiet {
    display: none;
  }
  .tabs {
    position: sticky;
    top: 0;
    z-index: 6;
    display: flex;
    gap: 2px;
    margin: 0 calc(-1 * var(--space-3));
    padding: 0 var(--space-3);
    background: var(--bg);
    border-bottom: 1px solid var(--line);
  }
  [role='tab'] {
    flex: 1;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 7px;
    min-height: 46px;
    padding: 10px 8px 8px;
    border: 0;
    background: none;
    color: var(--muted);
    font-family: var(--font-poster);
    font-size: 15px;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    cursor: pointer;
    position: relative;
  }
  [role='tab']:hover {
    color: var(--text);
  }
  [role='tab'][aria-selected='true'] {
    color: var(--text);
  }
  [role='tab'][aria-selected='true']::after {
    content: '';
    position: absolute;
    left: 14%;
    right: 14%;
    bottom: -1px;
    height: 4px;
    background: var(--crimson);
    transform: skewX(-24deg);
  }
  .badge {
    min-width: 20px;
    padding: 2px 6px 0;
    border-radius: 10px;
    background: var(--raised);
    color: var(--text);
    font-family: var(--font-body);
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0;
  }
  .stage {
    position: relative;
    height: max(30vh, 210px);
    margin-right: var(--sheet-side, 0px);
    display: flex;
    align-items: flex-end;
    justify-content: center;
    transition: height var(--dur-mid) var(--ease-out);
  }
  .stage.big {
    height: max(62dvh, 300px);
  }
  /* The show on a phone: the sky takes the screen below the header while the cards are dealt, and
     everything else waits, in place, for the band to come back. */
  .discover.show:not(.wide) .stage {
    position: fixed;
    z-index: 4;
    left: var(--space-3);
    right: var(--space-3);
    top: calc(var(--show-top) + var(--space-2));
    bottom: var(--space-3);
    height: auto;
    margin: 0;
    transition: none;
  }
  .discover.show:not(.wide) > :not(.stage) {
    visibility: hidden;
  }
  .skip {
    position: absolute;
    z-index: 3;
    left: 50%;
    bottom: var(--space-4);
    transform: translateX(-50%);
    padding: 9px 22px 7px;
    pointer-events: auto;
    animation: rise var(--dur-mid) var(--ease-out);
  }
  .hint {
    margin: 0 var(--space-3) var(--space-3);
    max-width: 46ch;
    text-align: center;
    padding: 10px 20px 8px;
    background: var(--surface-solid);
    border: var(--border);
    box-shadow: 4px 4px 0 var(--crimson);
    color: var(--muted);
    font-size: var(--text-sm);
    animation: rise var(--dur-mid) var(--ease-out);
  }
  .left {
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
  }
  .panel-body {
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
  }
  .empty {
    padding: var(--space-4);
    border: 1px dashed var(--line-strong);
    color: var(--muted);
    text-align: center;
  }
  .empty p,
  .map-note {
    margin: 0;
  }
  .map-note {
    font-size: var(--text-sm);
    color: var(--muted);
    text-align: center;
  }

  /* ---------- Discover: side by side (wide screens) ---------- */
  .discover.wide {
    display: grid;
    grid-template-columns: 400px minmax(0, 1fr);
    grid-template-rows: auto auto minmax(0, 1fr);
    grid-template-areas:
      'command command'
      'tabs stage'
      'left stage';
    gap: var(--space-3) var(--space-5);
    height: calc(100dvh - 68px);
    padding: 0 var(--space-5) var(--space-5);
  }
  .discover.wide.has-detail {
    grid-template-columns: 400px minmax(0, 1fr) 440px;
    grid-template-areas:
      'command command command'
      'tabs stage right'
      'left stage right';
  }
  .wide .command {
    grid-area: command;
    grid-template-columns: minmax(0, 640px) auto minmax(0, 1fr);
    align-items: center;
    column-gap: var(--space-5);
  }
  .wide .command .omni-wrap :global(.note) {
    position: absolute;
    top: calc(100% + 4px);
  }
  .wide .find.quiet {
    display: inline-flex;
  }
  .wide .tabs {
    grid-area: tabs;
    position: static;
    margin: 0;
    padding: 0;
    background: none;
  }
  .wide .stage {
    grid-area: stage;
    height: auto;
  }
  .wide .left {
    grid-area: left;
    min-height: 0;
    overflow-y: auto;
    scrollbar-width: thin;
    scrollbar-color: var(--line) transparent;
    padding: 2px 8px var(--space-2) 2px;
  }
  /* By day the night takes the page for the deal: what you read beside the sky keeps its paper. */
  :global([data-theme='light']) .wide :is(.command, .tabs, .left) {
    background: var(--bg);
  }
  .wide .right {
    grid-area: right;
    display: flex;
    flex-direction: column;
    min-height: 0;
  }

  @media (max-width: 900px) {
    .lockup {
      --lockup: clamp(46px, 13vw, 88px);
    }
  }
  @media (max-width: 760px) {
    .title {
      padding: var(--space-3) var(--space-4) var(--space-6);
      align-content: start;
    }
    .lead {
      margin-top: var(--space-4);
      font-size: var(--text-md);
    }
    .entry {
      margin-top: var(--space-5);
    }
    .fan {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 14px 10px;
    }
    .fan li {
      margin: 0;
    }
    .preset {
      width: 100%;
      height: 196px;
      padding: 12px 12px 18px;
      transform: rotate(calc(var(--k) * 1.6deg));
    }
    .thumb {
      width: 68px;
      margin-left: -34px;
      transform: translateX(calc(var(--j) * 30px)) rotate(calc(var(--j) * 7deg)) translateY(calc(var(--j) * var(--j) * 4px));
    }
    .pname {
      font-size: 19px;
    }
  }
</style>

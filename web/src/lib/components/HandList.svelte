<script lang="ts">
  /**
   * Your hand, as art cards (ADR-0024): each pick's Steam art with its rank and suit, its closeness
   * tier and the one reason that carried it most ("Because you love Rust and Arma 3"). Rows are
   * dealt in as each card lands. On a phone a tap opens the pick's sheet; beside the sky it selects.
   */
  import { untrack } from 'svelte';
  import { PIPS, rankLabel, rankName, SUITS, suitOf } from '../cards';
  import { list, pct } from '../format';
  import { describe as filterWords, hasFilters } from '../query';
  import * as sfx from '../sfx';
  import { settings } from '../settings.svelte';
  import { colorAt, tier } from '../sky';
  import { app } from '../state.svelte';
  import GameArt from './GameArt.svelte';

  let { closeness, onopen }: { closeness: Float32Array | null; onopen?: (t: number) => void } = $props();

  const result = $derived(app.result);
  const games = $derived(app.slice?.games ?? []);
  const n = $derived(result?.picks.length ?? 0);
  const firstVisible = $derived(n - app.landed);
  const suits = $derived(result ? result.explanations.map((e) => suitOf(e.attributions)) : []);

  // On a phone the hand waits out the show, then its cards are dealt in one after another.
  let arrive = $state(false);
  let wasShow = false;
  $effect(() => {
    const showing = app.show;
    untrack(() => {
      if (wasShow && !showing && !app.wide) {
        arrive = true;
        setTimeout(() => (arrive = false), 1400);
      }
      wasShow = showing;
    });
  });

  /** The games that carried a pick: the biggest positive share, and the next if it is close. */
  function because(t: number): string {
    const e = result?.explanations[t];
    if (!e) return '';
    const pos = e.attributions.filter((a) => a.total > 0).sort((a, b) => b.total - a.total || a.game - b.game);
    if (!pos.length) return '';
    const whole = pos.reduce((s, a) => s + a.total, 0);
    const names = [games[pos[0].game].title];
    if (pos.length > 1 && pos[0].total / whole < 0.75) names.push(games[pos[1].game].title);
    return `Because you love ${list(names)}`;
  }

  function choose(t: number): void {
    app.selected = t;
    sfx.select();
    onopen?.(t);
  }

  function onKey(e: KeyboardEvent): void {
    if (!result) return;
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') app.selected = (app.selected + 1) % n;
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') app.selected = (app.selected - 1 + n) % n;
    else return;
    e.preventDefault();
    sfx.select();
    document.getElementById(`pick-${app.selected}`)?.focus();
  }
</script>

{#if result}
  <section class="hand" aria-labelledby="hand-title">
    <div class="head">
      <h2 id="hand-title" class="sr-only">Your hand</h2>
      <span class="count">{n} cards</span>
    </div>
    {#if app.stale && !app.running}
      <p class="stale" role="status">
        <span>Your sky has changed since this hand was dealt.</span>
        <button class="update" onclick={() => app.find()}>Deal the new hand</button>
      </p>
    {/if}
    <div role="region" aria-label="Your picks">
      <ol class:arrive>
        {#each result.picks as p, t (p)}
          {@const c = closeness?.[p] ?? 0}
          {@const suit = suits[t] ?? 'hearts'}
          {#if t >= firstVisible}
            <li class:landing={app.falling} style:--i={t}>
              <button
                id={`pick-${t}`}
                class="row"
                class:selected={app.selected === t && !app.falling}
                aria-pressed={app.selected === t}
                tabindex={app.selected === t ? 0 : -1}
                onclick={() => choose(t)}
                onkeydown={onKey}
              >
                <span class="pic" aria-hidden="true">
                  <GameArt game={games[p]} eager={t < 4} />
                  <span class="mini {suit}">
                    <span class="idx">{rankLabel(t)}</span>
                    <svg viewBox="0 0 24 24"><path d={PIPS[suit]} /></svg>
                  </span>
                </span>
                <span class="sr-only">{rankName(t)} of {SUITS[suit].name.toLowerCase()}:</span>
                <span class="text">
                  <span class="name display"
                    >{#if app.saved.includes(p)}<svg class="saved" viewBox="0 0 24 24" role="img" aria-label="Saved"><path d="M6 3h12v18l-6-4.5L6 21z" /></svg
                      >{/if}{games[p].title}</span
                  >
                  <span class="tier">
                    <svg class="dot" viewBox="0 0 24 24" aria-hidden="true"><path d={PIPS.star} fill={colorAt(settings.palette, c)} /></svg>
                    <span
                      >{tier(c).name}{#if result.variety[t]}<span class="variety">, picked for variety</span>{/if}{#if games[p].positive != null && (games[p].reviews ?? 0) >= 10}<span
                          class="rev">· {pct(games[p].positive ?? 0)} positive</span
                        >{/if}</span
                    >
                  </span>
                  <span class="why">{because(t)}</span>
                </span>
              </button>
            </li>
          {/if}
        {/each}
      </ol>
    </div>
    {#if n < 10 && hasFilters(app.filters)}
      <p class="few" role="status">
        {#if n === 0}
          No game among the {games.length.toLocaleString('en-US')} passes every filter ({filterWords(app.filters).join(', ')}). Remove one to widen the search.
        {:else}
          Only {n} {n === 1 ? 'game passes' : 'games pass'} every filter ({filterWords(app.filters).join(', ')}), so your hand is short.
        {/if}
      </p>
    {/if}
    {#if !app.falling}
      <div class="more">
        <button class="btn ghost" disabled={app.running} onclick={() => app.anotherHand()}>Deal another hand</button>
        {#if app.passed.length}
          <button class="back" disabled={app.running} onclick={() => app.firstHand()}>Back to the first hand</button>
        {/if}
      </div>
    {/if}
    <p class="suits">
      <span class="h"><svg viewBox="0 0 24 24" aria-hidden="true"><path d={PIPS.hearts} /></svg>Hearts: {SUITS.hearts.plain}</span>
      <span class="c"><svg viewBox="0 0 24 24" aria-hidden="true"><path d={PIPS.clubs} /></svg>Clubs: {SUITS.clubs.plain}</span>
    </p>
  </section>
{/if}

<style>
  .hand {
    display: flex;
    flex-direction: column;
    gap: var(--space-2);
  }
  .head {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    min-height: 20px;
  }
  h2 {
    font-size: 22px;
    line-height: 1;
  }
  .count {
    font-size: var(--text-xs);
    color: var(--muted);
  }
  ol {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  li.landing {
    animation: dealt 560ms var(--ease-pop);
  }
  .arrive li {
    animation: dealt 520ms var(--ease-pop) calc(var(--i) * 55ms) backwards;
  }
  @keyframes dealt {
    0% {
      opacity: 0;
      transform: translate(26px, -14px) rotate(6deg);
      filter: brightness(2);
    }
    45% {
      opacity: 1;
      filter: brightness(1.5);
    }
    100% {
      transform: none;
      filter: none;
    }
  }
  .row {
    width: 100%;
    display: grid;
    grid-template-columns: 124px minmax(0, 1fr);
    align-items: center;
    gap: var(--space-3);
    text-align: left;
    background: var(--surface);
    border: 1px solid var(--line);
    padding: 6px 10px 6px 6px;
    cursor: pointer;
    box-shadow: var(--panel-shadow);
    transition:
      background var(--dur-fast) var(--ease-out),
      border-color var(--dur-fast) var(--ease-out),
      transform var(--dur-fast) var(--ease-out);
  }
  .row:hover {
    background: var(--raised);
  }
  .row.selected {
    border-color: var(--crimson);
    background: linear-gradient(90deg, color-mix(in srgb, var(--crimson) 16%, var(--raised)), var(--raised) 70%);
    box-shadow:
      inset 3px 0 0 var(--crimson),
      var(--panel-shadow);
  }
  /* The art with a miniature card on its corner: the rank and the suit pip, printed on bone. */
  .pic {
    position: relative;
    padding: 0 0 0 10px;
  }
  .pic :global(.art) {
    border: 1px solid color-mix(in srgb, var(--line) 80%, transparent);
  }
  .mini {
    position: absolute;
    left: 0;
    top: 50%;
    width: 24px;
    height: 34px;
    margin-top: -17px;
    border-radius: 4px;
    background: var(--bone);
    color: var(--crimson);
    display: flex;
    flex-direction: column;
    align-items: center;
    padding-top: 4px;
    box-shadow: 2px 2px 0 rgb(26 14 24 / 0.55);
    transition: transform 220ms var(--ease-pop);
  }
  .mini.clubs {
    color: var(--club);
  }
  .idx {
    font-family: var(--font-poster);
    font-size: 13px;
    line-height: 1;
  }
  .mini svg {
    width: 9px;
    height: 9px;
    margin-top: 2px;
    fill: currentColor;
  }
  .row:hover .mini {
    transform: translateY(-2px);
  }
  .row.selected .mini {
    transform: translate(-2px, -3px) rotate(-7deg);
    box-shadow: 2px 2px 0 var(--crimson);
  }
  .text {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
  }
  .name {
    font-size: 17px;
    line-height: 1.2;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .tier {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: var(--text-xs);
    color: var(--muted);
  }
  .dot {
    width: 10px;
    height: 10px;
    flex: none;
  }
  .variety {
    color: var(--link);
  }
  .why {
    font-size: var(--text-xs);
    color: var(--text);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .why:empty {
    display: none;
  }
  .stale {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px var(--space-3);
    margin: 0;
    padding: var(--space-2) var(--space-3);
    border-left: 3px solid var(--crimson);
    background: color-mix(in srgb, var(--crimson) 10%, var(--surface));
    font-size: var(--text-sm);
  }
  .update {
    border: 0;
    background: none;
    padding: 6px 0;
    color: var(--crimson-text);
    font-weight: 700;
    text-decoration: underline;
    text-underline-offset: 3px;
    cursor: pointer;
  }
  .saved {
    width: 13px;
    height: 13px;
    margin-right: 5px;
    vertical-align: -1px;
    fill: var(--crimson);
  }
  .rev {
    margin-left: 6px;
  }
  .more {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-4);
    margin-top: var(--space-2);
  }
  .back {
    border: 0;
    background: none;
    color: var(--link);
    text-decoration: underline;
    text-underline-offset: 3px;
    cursor: pointer;
    font-size: var(--text-sm);
    padding: 8px 0;
  }
  .few {
    margin: var(--space-2) 0 0;
    padding: var(--space-2) var(--space-3);
    border-left: 3px solid var(--quantum);
    background: color-mix(in srgb, var(--quantum) 12%, transparent);
    font-size: var(--text-sm);
  }
  .suits {
    margin: var(--space-2) 0 0;
    display: flex;
    flex-wrap: wrap;
    gap: 4px var(--space-4);
    font-size: var(--text-xs);
  }
  .suits span {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .suits svg {
    width: 12px;
    height: 12px;
    fill: currentColor;
  }
  .suits .h {
    color: var(--crimson-text);
  }
  .suits .c {
    color: var(--quantum-text);
  }
  @media (max-width: 420px) {
    .row {
      grid-template-columns: 108px minmax(0, 1fr);
    }
    .name {
      font-size: 16px;
    }
  }
</style>

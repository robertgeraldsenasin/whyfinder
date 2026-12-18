<script lang="ts">
  import { int, price, studio } from '../format';
  import * as sfx from '../sfx';
  import { app } from '../state.svelte';
  import GameArt from './GameArt.svelte';

  const g = $derived(app.inspect !== null ? app.slice?.games[app.inspect] : null);
  const owned = $derived(app.inspect !== null && app.history.some((h) => h.index === app.inspect));
</script>

{#if g && app.inspect !== null}
  <div class="anchor" data-anchor-game={app.inspect}>
    <div class="card on-bone" role="dialog" aria-label={`About ${g.title}`}>
      <button class="close" aria-label="Close" onclick={() => (app.inspect = null)}>
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4 L12 12 M12 4 L4 12" /></svg>
      </button>
      <span class="pic" aria-hidden="true"><GameArt game={g} eager /></span>
      <p class="title display">{g.title}</p>
      {#if g.developer}<p class="dev">{studio(g.developer)}{g.year ? `, ${g.year}` : ''}</p>{/if}
      {#if g.isNew}
        <p class="facts">{price(g.price)}. Newer than the play data: {int(g.reviews ?? 0)} Steam reviews{g.positive != null ? `, ${Math.round(g.positive * 100)}% positive` : ''}. It reaches you through its tags and studios.</p>
      {:else}
        <p class="facts">{price(g.price)}. Recommended by {int(g.plays)} players in the training data.</p>
      {/if}
      {#if g.tags.length}<p class="tags">{g.tags.slice(0, 5).join(', ')}</p>{/if}
      <button
        class="btn primary"
        disabled={owned || app.history.length >= 12}
        onclick={() => {
          app.add(app.inspect!);
          sfx.twinkle();
          app.inspect = null;
        }}>{owned ? 'Already in your sky' : 'Add to your sky'}</button
      >
    </div>
  </div>
{/if}

<style>
  .anchor {
    position: fixed;
    left: 0;
    top: 0;
    z-index: 25;
    pointer-events: none;
  }
  /* A card turned up from the sky: bone, inner rule, ink text. */
  .card {
    position: relative;
    pointer-events: auto;
    width: 264px;
    max-width: calc(100vw - 16px);
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: var(--space-4) var(--space-4) var(--space-4);
    border-radius: 10px;
    box-shadow:
      6px 6px 0 var(--crimson),
      var(--pop-shadow);
    animation: turn 360ms var(--ease-pop);
    transform-origin: 0 100%;
  }
  .pic {
    margin: 0 34px 4px 0;
    border: 1px solid var(--on-bone);
  }
  .card::before {
    content: '';
    position: absolute;
    inset: 5px;
    border: 1px solid rgb(26 14 24 / 0.22);
    border-radius: 7px;
    pointer-events: none;
  }
  @keyframes turn {
    from {
      opacity: 0;
      transform: rotate(-8deg) translateY(10px) scale(0.92);
    }
  }
  .title {
    margin: 0;
    font-family: var(--font-display);
    font-weight: 400;
    font-size: 22px;
    line-height: 1.15;
    padding-right: 22px;
  }
  .facts,
  .dev,
  .tags {
    margin: 0;
    font-size: var(--text-sm);
    color: var(--on-bone-muted);
  }
  .dev {
    color: var(--on-bone);
    font-weight: 600;
  }
  .close {
    position: absolute;
    top: 8px;
    right: 8px;
    width: 28px;
    height: 28px;
    display: grid;
    place-items: center;
    border: 0;
    background: transparent;
    color: var(--on-bone-muted);
    cursor: pointer;
  }
  .close:hover {
    color: var(--crimson);
  }
  .close svg {
    width: 12px;
    height: 12px;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
  }
  .btn {
    margin-top: 6px;
    justify-content: center;
  }
</style>

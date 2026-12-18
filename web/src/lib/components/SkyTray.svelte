<script lang="ts">
  /** Your sky: the games you love, with their art, the hours that weigh them, and remove. */
  import { app } from '../state.svelte';
  import GameArt from './GameArt.svelte';

  const games = $derived(app.slice?.games ?? []);
</script>

<section class="tray" aria-labelledby="your-sky">
  <div class="head">
    <h2 id="your-sky" class="sr-only">Your sky</h2>
    <span class="count">{app.history.length} of 12 games</span>
  </div>
  {#if app.history.length}
    <ul class="mine" aria-label="Your games and hours played">
      {#each app.history as h (h.index)}
        <li>
          <span class="thumb" aria-hidden="true"><GameArt game={games[h.index]} /></span>
          <span class="title">{games[h.index]?.title}</span>
          <label class="hours">
            <span class="sr-only">Hours played in {games[h.index]?.title}</span>
            <input
              type="number"
              min="0"
              max="5000"
              step="1"
              inputmode="numeric"
              value={h.hours}
              onchange={(e) => app.setHours(h.index, Math.max(0, Number((e.currentTarget as HTMLInputElement).value) || 0))}
            />
            <span aria-hidden="true">h</span>
          </label>
          <button class="remove" aria-label={`Remove ${games[h.index]?.title}`} onclick={() => app.remove(h.index)}>
            <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4 L12 12 M12 4 L4 12" /></svg>
          </button>
        </li>
      {/each}
    </ul>
  {/if}
  <p class="note">Hours tell the engine how much each game counts. Add games with the box above, or tap any star in the sky.</p>
</section>

<style>
  .tray {
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
  }
  .head {
    display: flex;
    justify-content: flex-end;
  }
  h2 {
    font-size: 22px;
    line-height: 1;
  }
  .count {
    font-size: var(--text-xs);
    color: var(--muted);
  }
  .mine {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .mine li {
    display: grid;
    grid-template-columns: 72px minmax(0, 1fr) auto auto;
    align-items: center;
    gap: var(--space-3);
    padding: 6px 4px 6px 6px;
    background: var(--surface);
    border: 1px solid var(--line);
    box-shadow: var(--panel-shadow);
    animation: deal var(--dur-mid) var(--ease-pop);
  }
  .title {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-weight: 600;
  }
  .hours {
    display: inline-flex;
    align-items: center;
    gap: 3px;
    color: var(--muted);
    font-size: var(--text-sm);
  }
  .hours input {
    width: 62px;
    min-height: 36px;
    text-align: right;
    border: 1px solid var(--line-strong);
    border-radius: 0;
    background: var(--field);
    color: var(--text);
    padding: 3px 6px;
  }
  .hours input:hover,
  .hours input:focus {
    border-color: var(--crimson-text);
  }
  .remove {
    width: 36px;
    height: 36px;
    display: grid;
    place-items: center;
    border: 0;
    background: transparent;
    color: var(--muted);
    cursor: pointer;
  }
  .remove svg {
    width: 12px;
    height: 12px;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
  }
  .remove:hover {
    color: var(--crimson-text);
    background: var(--raised);
  }
  .note {
    margin: 0;
    font-size: var(--text-xs);
    color: var(--muted);
  }
</style>

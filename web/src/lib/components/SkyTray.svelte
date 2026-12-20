<script lang="ts">
  /**
   * Your sky: the games you love, with their art, the hours that weigh them, and remove; share it or
   * start over; and the games you saved for later or hid (#122).
   */
  import { app } from '../state.svelte';
  import { toasts } from '../toast.svelte';
  import GameArt from './GameArt.svelte';

  const games = $derived(app.slice?.games ?? []);

  /** The phone's share sheet where there is one, else the clipboard. */
  async function share(): Promise<void> {
    const url = app.shareLink();
    const text = `My sky on Whyfinder: ${app.history.map((h) => games[h.index].title).join(', ')}`;
    try {
      if (navigator.share && matchMedia('(pointer: coarse)').matches) {
        await navigator.share({ title: 'Whyfinder', text, url });
        return;
      }
      await navigator.clipboard.writeText(url);
      toasts.show('Link copied: it opens your sky and filters anywhere.');
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return;
      toasts.show(`Copy this link: ${url}`);
    }
  }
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
  {#if app.history.length}
    <div class="tools">
      <button class="btn ghost" onclick={share}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15V3m0 0L7.5 7.5M12 3l4.5 4.5M5 12v8h14v-8" /></svg>
        Share your sky
      </button>
      <button class="btn ghost" onclick={() => app.startOver()}>Start over</button>
    </div>
  {/if}

  {#if app.saved.length}
    <h3 id="saved-title">Saved for later</h3>
    <ul class="mine small" aria-labelledby="saved-title">
      {#each app.saved as i (i)}
        <li>
          <span class="thumb" aria-hidden="true"><GameArt game={games[i]} /></span>
          <a class="title" href={`https://store.steampowered.com/app/${games[i].id}`} target="_blank" rel="noreferrer">{games[i].title}</a>
          <button class="remove" aria-label={`Take ${games[i].title} off your saved list`} onclick={() => app.toggleSave(i)}>
            <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4 L12 12 M12 4 L4 12" /></svg>
          </button>
        </li>
      {/each}
    </ul>
  {/if}

  {#if app.hidden.length}
    <h3 id="hidden-title">Not for you</h3>
    <ul class="mine small" aria-labelledby="hidden-title">
      {#each app.hidden as i (i)}
        <li>
          <span class="thumb" aria-hidden="true"><GameArt game={games[i]} /></span>
          <span class="title">{games[i].title}</span>
          <button class="show" onclick={() => app.unhide(i)}>Deal again</button>
        </li>
      {/each}
    </ul>
  {/if}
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
  .tools {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-3);
  }
  .tools svg {
    width: 15px;
    height: 15px;
    margin-right: 6px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  h3 {
    margin: var(--space-3) 0 0;
    font-size: 15px;
  }
  .small li {
    grid-template-columns: 56px minmax(0, 1fr) auto;
  }
  a.title {
    color: var(--text);
  }
  a.title:hover {
    color: var(--crimson-text);
  }
  .show {
    min-height: 36px;
    padding: 4px 10px;
    border: 1px solid var(--line-strong);
    background: none;
    color: var(--text);
    font-size: var(--text-sm);
    cursor: pointer;
  }
  .show:hover {
    border-color: var(--crimson-text);
  }
</style>

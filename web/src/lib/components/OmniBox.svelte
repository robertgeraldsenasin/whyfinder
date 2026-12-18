<script lang="ts">
  /**
   * One box for both ways in (ADR-0024): type a game and pick it from the list to add it to your sky,
   * or write what you want and press Ask (FR-18, FR-23, FR-24). A description is read as before:
   * titles join your sky, tags, price and years become filters, and the words left over are asked.
   * The list never takes Enter by itself; the arrow keys choose a game first.
   */
  import * as sfx from '../sfx';
  import { app } from '../state.svelte';
  import GameArt from './GameArt.svelte';

  let { size = 'compact', deal = false }: { size?: 'hero' | 'compact'; deal?: boolean } = $props();

  let text = $state('');
  let active = $state(-1);
  let open = $state(false);
  let note = $state('');
  let input: HTMLInputElement;
  const id = $derived(`omni-${size}`);
  const listId = $derived(`omni-options-${size}`);

  const games = $derived(app.slice?.games ?? []);
  const owned = $derived(new Set(app.history.map((h) => h.index)));
  const full = $derived(app.history.length >= 12);
  const matches = $derived.by(() => {
    const q = text.trim().toLowerCase();
    if (q.length < 2 || full) return [] as number[];
    const hits: [number, number][] = [];
    games.forEach((g, i) => {
      if (owned.has(i)) return;
      const at = g.title.toLowerCase().indexOf(q);
      if (at >= 0) hits.push([i, (at === 0 ? 0 : 1) * 1e9 - (g.plays || (g.reviews ?? 0) / 20)]);
    });
    return hits
      .sort((a, b) => a[1] - b[1])
      .slice(0, 6)
      .map(([i]) => i);
  });
  const showList = $derived(open && matches.length > 0);
  const placeholder = $derived(
    !games.length
      ? 'Loading the games…'
      : full
        ? 'Your sky is full. Ask anything'
        : size === 'hero'
          ? `Search ${games.length.toLocaleString('en-US')} games, or ask anything`
          : 'Add a game, or ask in your own words',
  );

  function choose(i: number): void {
    sfx.unlock();
    app.add(i);
    sfx.twinkle();
    note = `${games[i].title} added to your sky.`;
    text = '';
    open = false;
    active = -1;
    requestAnimationFrame(() => input?.focus());
  }

  function submit(event: SubmitEvent): void {
    event.preventDefault();
    if (showList && active >= 0) {
      choose(matches[active]);
      return;
    }
    if (!text.trim() || !app.ready) return;
    sfx.unlock();
    const before = app.history.length;
    const { added, filters } = app.describe(text);
    const parts = [];
    if (added) parts.push(`${added} ${added === 1 ? 'game' : 'games'} added to your sky`);
    if (filters) parts.push(`${filters} ${filters === 1 ? 'filter' : 'filters'} set`);
    note = parts.length ? `${parts.join(', ')}.` : '';
    if (added || filters) sfx.twinkle();
    text = '';
    open = false;
    active = -1;
    // Titles join your sky and the rest is asked: "like Portal 2, co-op, short puzzles" asks for
    // "short puzzles" with Portal 2 as your taste and co-op as a filter.
    if (app.unresolved.length) void app.ask(app.unresolved.join(', '));
    else app.asked = null;
    if (deal && app.history.length > 0 && before === 0) void app.find();
  }

  function onKey(e: KeyboardEvent): void {
    if (e.key === 'ArrowDown' && matches.length) {
      e.preventDefault();
      open = true;
      active = Math.min(active + 1, matches.length - 1);
    } else if (e.key === 'ArrowUp' && matches.length) {
      e.preventDefault();
      active = Math.max(active - 1, -1);
    } else if (e.key === 'Escape' && open) {
      e.stopPropagation();
      open = false;
      active = -1;
    }
  }
</script>

<form class="omni {size}" onsubmit={submit} role="search" aria-label="Add a game or ask">
  <div class="field">
    <span class="stub" aria-hidden="true">
      <svg class="icon" viewBox="0 0 24 24"><path d="M12 1l2.3 8.7L23 12l-8.7 2.3L12 23l-2.3-8.7L1 12l8.7-2.3z" /></svg>
    </span>
    <label class="sr-only" for={id}>Add a game or ask in your own words</label>
    <input
      bind:this={input}
      {id}
      type="text"
      role="combobox"
      autocomplete="off"
      enterkeyhint="search"
      aria-expanded={showList}
      aria-controls={listId}
      aria-autocomplete="list"
      aria-activedescendant={showList && active >= 0 ? `${listId}-${matches[active]}` : undefined}
      {placeholder}
      bind:value={text}
      oninput={() => {
        open = true;
        active = -1;
      }}
      onkeydown={onKey}
      onblur={() => setTimeout(() => (open = false), 120)}
    />
    <button class="ask" type="submit" disabled={!app.ready || !text.trim()}>Ask</button>
    {#if size === 'hero'}<span class="admit" aria-hidden="true">Admit one</span>{/if}
    {#if showList}
      <ul id={listId} role="listbox" aria-label="Games to add">
        {#each matches as i, k (i)}
          <li
            id={`${listId}-${i}`}
            role="option"
            aria-selected={k === active}
            class:active={k === active}
            onmousedown={(e) => {
              e.preventDefault();
              choose(i);
            }}
          >
            <span class="thumb" aria-hidden="true"><GameArt game={games[i]} /></span>
            <span class="t">{games[i].title}</span>
            <span class="y">{games[i].year ?? ''}</span>
          </li>
        {/each}
      </ul>
    {/if}
  </div>
  <p class="note" aria-live="polite">{note}</p>
</form>

<style>
  .omni {
    position: relative;
    display: flex;
    flex-direction: column;
    gap: 6px;
    text-align: left;
  }
  /* Printed on bone with a crimson offset; on the title screen, an admission ticket. */
  .field {
    position: relative;
    display: flex;
    align-items: stretch;
    background: var(--bone);
    color: var(--on-bone);
    box-shadow: 4px 4px 0 var(--crimson);
    transition: box-shadow var(--dur-fast) var(--ease-out);
  }
  .field:focus-within {
    box-shadow:
      4px 4px 0 var(--crimson),
      0 0 0 2px var(--crimson);
  }
  .stub {
    flex: none;
    display: grid;
    place-items: center;
    width: 40px;
  }
  .icon {
    width: 15px;
    height: 15px;
    fill: var(--crimson);
  }
  input {
    flex: 1;
    min-width: 0;
    border: 0;
    background: transparent;
    color: var(--on-bone);
    border-radius: 0;
    padding: 12px 10px 10px 0;
    outline: none;
  }
  input::placeholder {
    color: var(--on-bone-muted);
  }
  .ask {
    flex: none;
    margin: 5px;
    padding: 6px 16px 4px;
    border: 0;
    background: var(--crimson);
    color: var(--bone);
    font-weight: 700;
    cursor: pointer;
    transform: skewX(var(--slant));
  }
  .ask:focus-visible {
    outline-color: var(--on-bone);
  }
  .ask[disabled] {
    cursor: default;
    background: transparent;
    color: var(--on-bone-muted);
    box-shadow: inset 0 0 0 1px rgb(26 14 24 / 0.3);
  }
  .hero .field {
    box-shadow: 7px 7px 0 var(--crimson);
  }
  .hero .field:focus-within {
    box-shadow:
      7px 7px 0 var(--crimson),
      0 0 0 3px var(--crimson);
  }
  .hero .stub {
    width: 70px;
    border-right: 2px dashed rgb(26 14 24 / 0.35);
  }
  .hero .icon {
    width: 24px;
    height: 24px;
  }
  .hero input {
    font-size: 19px;
    padding: 20px 14px 16px 18px;
  }
  .hero .ask {
    margin: 10px 4px 10px 0;
    padding: 8px 20px 6px;
    font-size: 17px;
  }
  .admit {
    flex: none;
    align-self: center;
    margin: 0 14px 0 8px;
    font-family: var(--font-poster);
    font-size: 13px;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--crimson);
    writing-mode: vertical-rl;
    transform: rotate(180deg);
  }
  ul {
    position: absolute;
    z-index: 20;
    left: 0;
    right: 0;
    top: calc(100% + 10px);
    margin: 0;
    padding: 6px;
    list-style: none;
    background: var(--surface-solid);
    border: var(--border);
    box-shadow:
      5px 5px 0 var(--crimson),
      var(--pop-shadow);
    color: var(--text);
    animation: rise var(--dur-fast) var(--ease-out);
  }
  li {
    display: grid;
    grid-template-columns: 64px minmax(0, 1fr) auto;
    align-items: center;
    gap: var(--space-3);
    padding: 6px 10px 6px 6px;
    cursor: pointer;
  }
  li.active,
  li:hover {
    background: var(--raised);
    box-shadow: inset 3px 0 0 var(--crimson);
  }
  .thumb {
    width: 64px;
  }
  .t {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .y {
    color: var(--muted);
    font-size: var(--text-sm);
  }
  .note {
    margin: 0;
    font-size: var(--text-xs);
    color: var(--muted);
  }
  .note:empty {
    display: none;
  }
  @media (max-width: 520px) {
    .hero .stub {
      width: 44px;
    }
    .hero input {
      font-size: 16px;
      padding: 15px 8px 12px 10px;
    }
    .hero .ask {
      padding: 6px 14px 4px;
      font-size: 16px;
    }
    .admit {
      display: none;
    }
  }
</style>

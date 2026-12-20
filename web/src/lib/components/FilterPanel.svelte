<script lang="ts">
  /**
   * Filters you can see and set (#122, FR-23): price, release years and tags, applied live with a
   * count of the games that pass. The same filters a description sets ("co-op, under $20"), so the
   * chips and the panel always agree. A native modal dialog: Esc and the backdrop close it.
   */
  import { int } from '../format';
  import { type Filters, NO_FILTERS, passes } from '../query';
  import { app } from '../state.svelte';

  let dialog: HTMLDialogElement;
  const f = $derived(app.filters);
  const games = $derived(app.slice?.games ?? []);
  const count = $derived(games.reduce((n, g) => n + (passes(g, f) ? 1 : 0), 0));
  const active = $derived(f.tags.length + (f.maxPrice !== null ? 1 : 0) + (f.yearMin !== null || f.yearMax !== null ? 1 : 0));

  const PRICES: [string, number | null][] = [
    ['Any price', null],
    ['Free', 0],
    ['Under $5', 5],
    ['Under $10', 10],
    ['Under $20', 20],
    ['Under $40', 40],
  ];
  const YEARS: [string, number | null, number | null][] = [
    ['Any year', null, null],
    ['2023 or later', 2023, null],
    ['2020 or later', 2020, null],
    ['2015 or later', 2015, null],
    ['2010 or later', 2010, null],
    ['Before 2010', null, 2009],
  ];
  /** The 24 tags most games carry, then any tag already chosen. */
  const tags = $derived.by(() => {
    const counts = new Map<string, number>();
    for (const g of games) for (const t of g.tags) counts.set(t, (counts.get(t) ?? 0) + 1);
    const top = [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 24).map(([t]) => t);
    return [...top, ...f.tags.filter((t) => !top.includes(t))];
  });

  const set = (next: Partial<Filters>) => (app.filters = { ...app.filters, ...next });
  const yearKey = (a: number | null, b: number | null) => `${a}-${b}`;

  export function open(): void {
    dialog.showModal();
  }

  function done(): void {
    dialog.close();
    if (app.history.length && (!app.result || app.stale)) void app.find();
  }
</script>

<button class="btn ghost filters-btn" onclick={open} aria-haspopup="dialog">
  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16M7 12h10M10 18h4" /></svg>
  Filters{#if active}<span class="badge">{active}</span>{/if}
</button>

<dialog bind:this={dialog} class="panel filters" aria-labelledby="filters-title" onclick={(e) => e.target === dialog && dialog.close()}>
  <header>
    <h2 id="filters-title">Filters</h2>
    <p class="count" aria-live="polite">{int(count)} of {int(games.length)} games pass</p>
  </header>
  <div class="body">
    <fieldset>
      <legend>Price</legend>
      <div class="opts">
        {#each PRICES as [label, value] (label)}
          <label class="opt"><input type="radio" name="price" checked={f.maxPrice === value} onchange={() => set({ maxPrice: value })} />{label}</label>
        {/each}
      </div>
    </fieldset>
    <fieldset>
      <legend>Released</legend>
      <div class="opts">
        {#each YEARS as [label, a, b] (label)}
          <label class="opt"
            ><input type="radio" name="year" checked={yearKey(f.yearMin, f.yearMax) === yearKey(a, b)} onchange={() => set({ yearMin: a, yearMax: b })} />{label}</label
          >
        {/each}
      </div>
    </fieldset>
    <fieldset>
      <legend>Tags <span class="hint">every pick has all you choose</span></legend>
      <div class="tags">
        {#each tags as t (t)}
          <button
            class="tag"
            aria-pressed={f.tags.includes(t)}
            onclick={() => set({ tags: f.tags.includes(t) ? f.tags.filter((x) => x !== t) : [...f.tags, t] })}>{t}</button
          >
        {/each}
      </div>
    </fieldset>
  </div>
  <footer>
    <button class="btn ghost" disabled={!active} onclick={() => (app.filters = NO_FILTERS)}>Clear filters</button>
    <button class="btn primary" onclick={done}>{app.history.length && (!app.result || app.stale) ? 'Show my picks' : 'Done'}</button>
  </footer>
</dialog>

<style>
  .filters-btn {
    gap: 6px;
  }
  .filters-btn svg {
    width: 16px;
    height: 16px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
  }
  .badge {
    min-width: 20px;
    margin-left: 4px;
    padding: 2px 6px 0;
    border-radius: 10px;
    background: var(--crimson);
    color: var(--bone);
    font-size: 12px;
    font-weight: 700;
  }
  dialog.filters {
    width: min(560px, calc(100vw - 24px));
    max-height: min(86dvh, 760px);
    padding: 0;
    color: var(--text);
    background: var(--surface-solid);
    box-shadow:
      6px 6px 0 var(--crimson),
      var(--pop-shadow);
    flex-direction: column;
  }
  dialog.filters[open] {
    display: flex;
    animation: rise var(--dur-mid) var(--ease-out);
  }
  dialog::backdrop {
    background: rgb(11 7 16 / 0.6);
  }
  header {
    padding: var(--space-4) var(--space-5) var(--space-2);
    border-bottom: 1px solid var(--line);
  }
  h2 {
    margin: 0;
    font-size: 24px;
  }
  .count {
    margin: 2px 0 0;
    font-size: var(--text-sm);
    color: var(--muted);
  }
  .body {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    overscroll-behavior: contain;
    padding: var(--space-3) var(--space-5);
  }
  fieldset {
    border: 0;
    margin: 0 0 var(--space-4);
    padding: 0;
  }
  legend {
    margin-bottom: var(--space-2);
    font-weight: 700;
  }
  .hint {
    font-weight: 400;
    font-size: var(--text-xs);
    color: var(--muted);
  }
  .opts {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 6px;
  }
  .opt {
    display: flex;
    align-items: center;
    gap: 8px;
    min-height: 40px;
    padding: 6px 10px;
    border: 1px solid var(--line);
    cursor: pointer;
    font-size: var(--text-sm);
  }
  .opt:has(input:checked) {
    border-color: var(--crimson);
    background: var(--raised);
  }
  .opt input {
    accent-color: var(--crimson);
  }
  .tags {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .tag {
    min-height: 36px;
    padding: 5px 12px 4px;
    border: 1px dashed var(--line-strong);
    background: none;
    color: var(--text);
    font-size: var(--text-sm);
    cursor: pointer;
  }
  .tag[aria-pressed='true'] {
    border-style: solid;
    border-color: var(--quantum-text);
    background: color-mix(in srgb, var(--quantum) 16%, transparent);
    color: var(--link);
    font-weight: 600;
  }
  footer {
    display: flex;
    justify-content: space-between;
    gap: var(--space-3);
    padding: var(--space-3) var(--space-5) var(--space-4);
    border-top: 1px solid var(--line);
  }
  @media (max-width: 760px) {
    dialog.filters {
      width: 100vw;
      max-width: 100vw;
      margin: auto 0 0;
      max-height: 88dvh;
      border-radius: 18px 18px 0 0;
    }
    .opts {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
</style>

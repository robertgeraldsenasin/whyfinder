<script lang="ts">
  /** Filters from a description (FR-18, FR-23): violet ticket chips you can remove. */
  import { describe as words } from '../query';
  import { app } from '../state.svelte';

  const f = $derived(app.filters);
  const chips = $derived([
    ...f.tags.map((t) => ({ label: t, kind: 'tag' as const, tag: t })),
    ...(f.maxPrice !== null ? [{ label: words({ ...f, tags: [], yearMin: null, yearMax: null })[0], kind: 'price' as const, tag: undefined }] : []),
    ...(f.yearMin !== null || f.yearMax !== null
      ? [{ label: words({ ...f, tags: [], maxPrice: null }).at(-1)!, kind: 'year' as const, tag: undefined }]
      : []),
  ]);
</script>

{#if chips.length}
  <ul class="chips" aria-label="Filters">
    {#each chips as c (c.label)}
      <li>
        <button class="chip-x" aria-label={`Remove filter ${c.label}`} onclick={() => app.removeFilter(c.kind, c.tag)}>
          {c.label}<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4 L12 12 M12 4 L4 12" /></svg>
        </button>
      </li>
    {/each}
  </ul>
{/if}

<style>
  .chips {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .chip-x {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    min-height: 32px;
    padding: 5px 10px 3px 12px;
    border: 1px dashed color-mix(in srgb, var(--quantum-text) 60%, transparent);
    background: color-mix(in srgb, var(--quantum) 14%, transparent);
    color: var(--link);
    font-size: var(--text-sm);
    font-weight: 600;
    cursor: pointer;
  }
  .chip-x:hover {
    border-style: solid;
  }
  .chip-x svg {
    width: 10px;
    height: 10px;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
  }
</style>

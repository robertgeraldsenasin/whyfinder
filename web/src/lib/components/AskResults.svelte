<script lang="ts">
  /**
   * The ask box's answer (ADR-0023): the games found for your words, fused with your taste when your
   * sky has games, each with one sentence built only from what was retrieved: the words it matched
   * and where, and the share of its score each of your games gave.
   */
  import * as sfx from '../sfx';
  import { app } from '../state.svelte';
  import GameArt from './GameArt.svelte';

  /** Bounded: a box of its own height under the title screen's field; else it flows with the page. */
  let { bounded = false }: { bounded?: boolean } = $props();

  const games = $derived(app.slice?.games ?? []);
  const asked = $derived(app.asked);
  const owned = $derived(new Set(app.history.map((h) => h.index)));
</script>

{#if app.asking}
  <p class="status micro" aria-live="polite">Searching {games.length.toLocaleString('en-US')} games…</p>
{:else if asked}
  <section class="asked" class:bounded aria-label={`Answers for ${asked.question}`}>
    <header>
      <p class="micro" aria-live="polite">
        {asked.picks.length ? `${asked.picks.length} for “${asked.question}”` : `Nothing matched “${asked.question}”`} · {asked.retrieval}, {asked.where === 'api'
          ? 'on the server'
          : 'in your browser'}
      </p>
      <button class="close" aria-label="Clear the answers" onclick={() => (app.asked = null)}>
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4 L12 12 M12 4 L4 12" /></svg>
      </button>
    </header>
    <ol>
      {#each asked.picks as p, k (p.game)}
        <li>
          <span class="n mono" aria-hidden="true">{k + 1}</span>
          <span class="thumb" aria-hidden="true">{#if games[p.game]}<GameArt game={games[p.game]} />{/if}</span>
          <div class="body">
            <p class="line">
              <button class="title" onclick={() => (app.inspect = p.game)}>{games[p.game]?.title}</button>
              {#if p.isNew}<span class="tag">new since 2022</span>{/if}
              {#if p.writtenBy === 'model'}<span class="tag model">reworded by a model, checked</span>{/if}
            </p>
            <p class="sentence">{p.sentence}</p>
          </div>
          <button
            class="add"
            aria-label={owned.has(p.game) ? `${games[p.game]?.title} is in your sky` : `Add ${games[p.game]?.title} to your sky`}
            disabled={owned.has(p.game) || app.history.length >= 12}
            onclick={() => {
              app.add(p.game);
              sfx.twinkle();
            }}
          >
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d={owned.has(p.game) ? 'M5 12.5 L10 17 L19 7' : 'M12 5v14M5 12h14'} /></svg>
          </button>
        </li>
      {/each}
    </ol>
  </section>
{/if}

<style>
  .status {
    margin: 0;
    color: var(--muted);
  }
  .asked {
    display: flex;
    flex-direction: column;
    gap: 6px;
    text-align: left;
    background: var(--surface-solid);
    border: var(--border);
    box-shadow:
      4px 4px 0 var(--quantum),
      var(--panel-shadow);
    padding: var(--space-3) var(--space-3) var(--space-2);
  }
  .bounded {
    max-height: min(52vh, 520px);
    overflow-y: auto;
    overscroll-behavior: contain;
  }
  header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: var(--space-2);
  }
  header p {
    margin: 0;
    color: var(--muted);
  }
  .close {
    flex: none;
    display: grid;
    place-items: center;
    width: 32px;
    height: 32px;
    border: 0;
    background: none;
    color: var(--muted);
    cursor: pointer;
  }
  .close svg,
  .add svg {
    width: 16px;
    height: 16px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
  }
  ol {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
  }
  li {
    display: grid;
    grid-template-columns: 18px 72px minmax(0, 1fr) 40px;
    gap: var(--space-2);
    align-items: start;
    padding: 8px 0;
    border-top: 1px solid var(--line);
  }
  .n {
    color: var(--quantum-text);
    font-size: var(--text-sm);
    padding-top: 2px;
  }
  .line {
    margin: 0;
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 6px;
  }
  .title {
    border: 0;
    background: none;
    padding: 0;
    color: var(--text);
    font: inherit;
    font-weight: 700;
    text-align: left;
    cursor: pointer;
    text-decoration: underline;
    text-decoration-color: var(--quantum);
    text-underline-offset: 3px;
  }
  .tag {
    font-size: var(--text-xs);
    color: var(--quantum-text);
    border: 1px dashed var(--quantum);
    padding: 0 6px;
  }
  .tag.model {
    color: var(--muted);
    border-color: var(--line);
  }
  .sentence {
    margin: 2px 0 0;
    font-size: var(--text-sm);
    color: var(--muted);
  }
  .thumb {
    padding-top: 3px;
  }
  .add {
    display: grid;
    place-items: center;
    width: 40px;
    height: 40px;
    border: 1px solid var(--line);
    background: var(--raised);
    color: var(--text);
    cursor: pointer;
  }
  .add[disabled] {
    cursor: default;
    color: var(--quantum-text);
    opacity: 0.8;
  }
</style>

<script lang="ts">
  /**
   * Zoom and recentre for the sky, in a corner of its band. Pinching, the wheel and a double tap do
   * the same; these are for one hand, a keyboard (+, − and 0 also work), or for finding your way
   * back after wandering off.
   */
  import { app } from '../state.svelte';

  const send = (kind: 'in' | 'out' | 'fit') => {
    app.skyCommand = { kind, seq: (app.skyCommand?.seq ?? 0) + 1 };
  };
</script>

<div class="controls night" class:away={app.falling} role="group" aria-label="Sky view" data-sky-controls>
  <button class="ctl" aria-label="Zoom in" title="Zoom in (+)" onclick={() => send('in')}>
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
  </button>
  <button class="ctl" aria-label="Zoom out" title="Zoom out (−)" onclick={() => send('out')}>
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14" /></svg>
  </button>
  <button class="ctl" aria-label="Recentre the sky" title="Recentre (0)" onclick={() => send('fit')}>
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5" />
      <circle cx="12" cy="12" r="2.2" />
    </svg>
  </button>
</div>

<style>
  .controls {
    position: absolute;
    top: var(--space-3);
    right: var(--space-3);
    z-index: 3;
    display: flex;
    flex-direction: column;
    gap: 6px;
    pointer-events: auto;
  }
  /* Out of the way while cards are being dealt. */
  .away {
    visibility: hidden;
  }
  .ctl {
    display: grid;
    place-items: center;
    width: 40px;
    height: 40px;
    padding: 0;
    border: 1px solid var(--line);
    background: var(--surface-solid);
    color: var(--text);
    cursor: pointer;
    box-shadow: 3px 3px 0 var(--crimson);
    transition: transform var(--dur-fast) var(--ease-out);
  }
  .ctl:hover {
    border-color: var(--muted);
  }
  .ctl:active {
    transform: translate(1px, 1px);
    box-shadow: 2px 2px 0 var(--crimson);
  }
  svg {
    width: 20px;
    height: 20px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2.2;
    stroke-linecap: square;
  }
  @media (prefers-reduced-motion: reduce) {
    .ctl {
      transition: none;
    }
  }
</style>

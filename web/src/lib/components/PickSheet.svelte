<script lang="ts">
  /**
   * A pick's detail on phones and tablets (ADR-0024): a sheet from the bottom edge that stops below
   * the sky's band, so the reason lines it draws stay in view. On a screen held sideways there is no
   * room below the band, so the sheet comes from the right and the band narrows to its left. Not modal: the sky above still pans
   * and zooms. Drag the handle or press the arrow to open it fully; the close button, Esc, the
   * back gesture or a drag down close it, and focus goes back to the card that opened it.
   */
  import type { Snippet } from 'svelte';
  import { onMount } from 'svelte';
  import { app } from '../state.svelte';

  let { onclose, children }: { onclose: () => void; children: Snippet } = $props();

  let sheet: HTMLDivElement;
  let full = $state(false);
  let half = $state(0);
  let drag = $state<number | null>(null);
  let start = 0;
  let viewport = $state(0);
  let side = $state(false);
  /** Beside the band, the sheet starts below the header, so the views and Settings stay in reach. */
  let top = $state(0);

  const height = $derived(Math.max(120, (full ? viewport * 0.92 : half) - (drag ?? 0)));

  function measure(): void {
    viewport = window.innerHeight;
    const wasSide = side;
    side = window.innerWidth > window.innerHeight && window.innerWidth >= 640;
    top = Math.max(0, Math.round(document.querySelector('header')?.getBoundingClientRect().bottom ?? 0));
    // Beside the band, the band gives the sheet its room and the sky frames its picks again.
    document.documentElement.style.setProperty('--sheet-side', side ? `${Math.min(440, Math.round(window.innerWidth * 0.48))}px` : '0px');
    if (side !== wasSide) requestAnimationFrame(() => window.dispatchEvent(new Event('resize')));
    const band = document.querySelector('[data-stage]')?.getBoundingClientRect();
    const below = band ? viewport - band.bottom - 10 : viewport * 0.55;
    // Down to 200 px rather than cover the band; the arrow opens it fully.
    half = Math.min(viewport * 0.74, Math.max(200, below));
  }

  function onGrab(e: PointerEvent): void {
    start = e.clientY;
    drag = 0;
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  }
  function onMove(e: PointerEvent): void {
    if (drag !== null) drag = e.clientY - start;
  }
  function onRelease(): void {
    if (drag === null) return;
    const d = drag;
    drag = null;
    if (d > 90) {
      if (full) full = false;
      else onclose();
    } else if (d < -60) full = true;
  }

  onMount(() => {
    const opener = document.activeElement as HTMLElement | null;
    const scrolled = window.scrollY;
    // The band must be on the screen for the lines to show: bring the page to its top.
    window.scrollTo({ top: 0, behavior: 'instant' });
    measure();
    const root = document.documentElement;
    const overflow = root.style.overflow;
    root.style.overflow = 'hidden';
    // The back gesture closes the sheet, not the page.
    history.pushState({ sheet: true }, '');
    let closedByBack = false;
    const onPop = () => {
      closedByBack = true;
      onclose();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !app.falling) onclose();
    };
    window.addEventListener('popstate', onPop);
    window.addEventListener('keydown', onKey);
    window.addEventListener('resize', measure);
    sheet.querySelector<HTMLElement>('[data-sheet-close]')?.focus({ preventScroll: true });
    return () => {
      window.removeEventListener('popstate', onPop);
      window.removeEventListener('keydown', onKey);
      window.removeEventListener('resize', measure);
      root.style.overflow = overflow;
      if (side) {
        root.style.setProperty('--sheet-side', '0px');
        requestAnimationFrame(() => window.dispatchEvent(new Event('resize')));
      }
      if (!closedByBack && history.state?.sheet) history.back();
      window.scrollTo({ top: scrolled, behavior: 'instant' });
      opener?.focus({ preventScroll: true });
    };
  });
</script>

<div
  bind:this={sheet}
  class="sheet"
  class:side
  class:dragging={drag !== null}
  role="dialog"
  aria-modal="false"
  aria-labelledby="pick-title"
  style:height={side ? undefined : `${height}px`}
  style:top={side ? `${top}px` : undefined}
>
  <div class="grab" onpointerdown={onGrab} onpointermove={onMove} onpointerup={onRelease} onpointercancel={onRelease} aria-hidden="true">
    <span></span>
  </div>
  <div class="bar">
    <button class="icon" aria-label={full ? 'Show the sky above' : 'Open the pick fully'} aria-expanded={full} onclick={() => (full = !full)}>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d={full ? 'M6 9 L12 15 L18 9' : 'M6 15 L12 9 L18 15'} /></svg>
    </button>
    <button class="icon" data-sheet-close aria-label="Close the pick" onclick={onclose}>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6 L18 18 M18 6 L6 18" /></svg>
    </button>
  </div>
  <div class="body">
    {@render children()}
  </div>
</div>

<style>
  .sheet {
    position: fixed;
    z-index: 30;
    pointer-events: auto;
    left: 0;
    right: 0;
    bottom: 0;
    display: flex;
    flex-direction: column;
    max-width: 760px;
    margin: 0 auto;
    background: var(--surface-solid);
    border: var(--border);
    border-bottom: 0;
    border-radius: 18px 18px 0 0;
    box-shadow:
      0 -2px 0 var(--crimson),
      var(--pop-shadow);
    animation: up var(--dur-mid) var(--ease-out);
    transition: height var(--dur-mid) var(--ease-out);
    overflow: hidden;
  }
  .sheet.dragging {
    transition: none;
  }
  .sheet.side {
    left: auto;
    width: var(--sheet-side);
    margin: 0;
    border-bottom: var(--border);
    border-right: 0;
    border-radius: 18px 0 0 18px;
    box-shadow:
      -2px 0 0 var(--crimson),
      var(--pop-shadow);
    animation-name: in;
  }
  .side .grab,
  .side [aria-expanded] {
    display: none;
  }
  @keyframes in {
    from {
      transform: translateX(100%);
    }
  }
  @keyframes up {
    from {
      transform: translateY(100%);
    }
  }
  .grab {
    position: absolute;
    left: 0;
    right: 0;
    top: 0;
    height: 30px;
    display: grid;
    place-items: center;
    touch-action: none;
    cursor: grab;
  }
  .grab span {
    width: 44px;
    height: 5px;
    border-radius: 3px;
    background: var(--line-strong);
  }
  .bar {
    position: absolute;
    z-index: 2;
    top: 6px;
    right: 8px;
    display: flex;
    gap: 6px;
  }
  .icon {
    width: 40px;
    height: 40px;
    display: grid;
    place-items: center;
    border: var(--border);
    border-radius: 50%;
    background: var(--surface-solid);
    color: var(--text);
    cursor: pointer;
  }
  .icon svg {
    width: 18px;
    height: 18px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .body {
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
    padding-top: 22px;
  }
  .body :global(.detail) {
    flex: 1;
    min-height: 0;
    border: 0;
    box-shadow: none;
    background: transparent;
  }
  .body :global(.detail::before) {
    display: none;
  }
  .body :global(.enter) {
    overscroll-behavior: contain;
  }
</style>

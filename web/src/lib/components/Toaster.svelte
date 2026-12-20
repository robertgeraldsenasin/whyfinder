<script lang="ts">
  /** The note at the foot of the screen (#122), read out politely. */
  import { toasts } from '../toast.svelte';

  const t = $derived(toasts.current);
</script>

<div class="toaster" role="status" aria-label="Notifications" aria-live="polite" aria-atomic="true">
  {#if t}
    {#key t.id}
      <div
        class="toast"
        role="presentation"
        onpointerenter={() => toasts.hold(true)}
        onpointerleave={() => toasts.hold(false)}
        onfocusin={() => toasts.hold(true)}
        onfocusout={() => toasts.hold(false)}
      >
        <span class="text">{t.text}</span>
        {#if t.action}
          <button class="act" onclick={() => toasts.act()}>{t.action.label}</button>
        {/if}
        <button class="x" aria-label="Dismiss" onclick={() => toasts.dismiss()}>
          <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4 L12 12 M12 4 L4 12" /></svg>
        </button>
      </div>
    {/key}
  {/if}
</div>

<style>
  .toaster {
    position: fixed;
    z-index: 70;
    left: 50%;
    bottom: calc(var(--space-4) + env(safe-area-inset-bottom, 0px));
    transform: translateX(-50%);
    width: min(560px, calc(100vw - 24px));
    display: flex;
    justify-content: center;
    pointer-events: none;
  }
  .toast {
    pointer-events: auto;
    display: flex;
    align-items: center;
    gap: var(--space-3);
    max-width: 100%;
    padding: 10px 8px 9px 16px;
    background: var(--on-bone);
    color: var(--bone);
    border-left: 4px solid var(--crimson);
    box-shadow: 5px 5px 0 var(--crimson), var(--pop-shadow);
    animation: rise var(--dur-mid) var(--ease-out);
  }
  .text {
    flex: 1;
    min-width: 0;
    font-size: var(--text-sm);
  }
  .act {
    flex: none;
    border: 0;
    background: none;
    color: #ff8fa0;
    font-weight: 700;
    padding: 8px 10px;
    cursor: pointer;
    text-decoration: underline;
    text-underline-offset: 3px;
  }
  .act:hover {
    color: var(--bone);
  }
  .x {
    flex: none;
    width: 34px;
    height: 34px;
    display: grid;
    place-items: center;
    border: 0;
    background: none;
    color: #cdbac6;
    cursor: pointer;
  }
  .x svg {
    width: 11px;
    height: 11px;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
  }
</style>

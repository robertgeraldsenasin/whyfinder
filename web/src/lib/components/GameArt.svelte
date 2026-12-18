<script lang="ts">
  /**
   * A game's Steam header image (ADR-0024): the catalogue's address, then Steam's usual one, then a
   * plate with the title, so a missing picture never leaves a hole. Decorative: the title is always
   * written next to it.
   */
  import type { SliceGame } from '../../engine/types';
  import { artUrl, usualArt } from '../format';

  let { game, eager = false }: { game: Pick<SliceGame, 'id' | 'title' | 'art'>; eager?: boolean } = $props();

  let tries = $state(0);
  $effect(() => {
    void game.id;
    tries = 0;
  });
  const src = $derived(tries === 0 ? artUrl(game) : tries === 1 && game.art ? usualArt(game.id) : null);
</script>

<span class="art">
  {#if src}
    <img
      {src}
      alt=""
      width="460"
      height="215"
      loading={eager ? 'eager' : 'lazy'}
      decoding="async"
      onerror={() => (tries = game.art ? tries + 1 : 2)}
    />
  {:else}
    <span class="plate" aria-hidden="true" data-title={game.title}></span>
  {/if}
</span>

<style>
  .art {
    position: relative;
    display: block;
    aspect-ratio: 460 / 215;
    overflow: hidden;
    background: var(--ink);
    container-type: inline-size;
  }
  img {
    display: block;
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
  /* No picture: the title on a small night sky, in the Names face. */
  .plate {
    position: absolute;
    inset: 0;
    display: grid;
    place-items: center;
    padding: 6% 8%;
    text-align: center;
    background:
      radial-gradient(circle at 28% 30%, rgb(123 77 255 / 0.55), transparent 62%),
      radial-gradient(circle at 76% 72%, rgb(209 23 58 / 0.55), transparent 58%),
      var(--ink);
    color: var(--bone);
    font-family: var(--font-display);
    font-size: max(10px, 8.5cqi);
    line-height: 1.12;
  }
  .plate::before {
    content: attr(data-title);
    display: -webkit-box;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }
</style>

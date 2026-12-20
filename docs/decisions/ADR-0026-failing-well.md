# ADR-0026: Failing well: retries, notes instead of a blank page, one search for site and API

- **Status:** Accepted
- **Date:** 2026-12-20
- **Deciders:** Robert Gerald Senasin
- **Issue:** #124

## Context

An audit of the system behind the demo and the API after #122 found faults that a visitor meets
only when something goes wrong, plus a few that happen every time:

- **Any failure after loading replaced the whole page** with "The sky did not load". A question the
  ask box could not answer, or a hand that could not be dealt, took away the sky, the hand and the
  box until a reload.
- **A worker that failed to load or died left every call waiting forever.** After a redeploy, an
  open tab whose worker script is gone stayed on "Setting the stage" for good.
- **No file was fetched twice.** One dropped request for a shard failed the hand. A failure while the
  ask box built its index was kept, so every later question failed too.
- **A missing `model.json` or `demo-slice.json` was read as JSON anyway,** and the visitor saw
  "Unexpected token '<'".
- **The catalogue engine kept every dense row it built** (8 bytes a game, about 105 KB a row at
  13,138 games), keyed by β. Dragging the β slider in Under the hood grew the tab by megabytes per
  step, without bound.
- **On a small phone the sky was sized for a page wider than the screen.** At 360 px the first paint
  was 385 px wide while the poster's font loaded. The canvases took that width and never shrank,
  because the window fired no resize when the page narrowed again.
- **The API's `/search` was the old substring match,** so "dark souls 3" and "gta v" found nothing
  there while the site found them (ADR-0025).
- **A blank question or description was accepted:** `"   "` asked the API for nothing and got 200.

## Decision

1. **Retry passing failures only.** Every model file is fetched through `fetchRead`
   (`web/src/engine/fetch.ts`). A dropped connection, a cut-off body, 408, 429 or 5xx is tried
   twice more, after 400 ms and then 1,200 ms. Any other status fails at once: a 404 means the file
   is not there. An answer that is not JSON, such as a dev server's index page, also fails at once.
   A shard or ask index that fails is not cached, so the next action tries again.
2. **After loading, failures are notes.** A failed question, hand or check shows a note that says
   what went wrong, with "Ask again" or "Try again". The page, the last hand (marked out of date)
   and the box stay. Only a load that fails still replaces the page, because there is nothing to
   show without the games.
3. **A worker that dies fails loudly.** `EngineClient` listens for `error` and `messageerror`. Every
   waiting call, and every later one, is rejected with "The engine stopped … Reload the page", and
   the worker is terminated. A body that cannot be cloned rejects only its own call.
4. **Dense rows are an LRU of 96** (about 10 MB at 13k games). That is enough for a full sky's B, Π
   and M rows and their neighbours, and a slider no longer grows the tab.
5. **The sky follows the page.** The Atlas's ResizeObserver resizes its canvases whenever the window
   size differs from theirs, not only on a resize event. The title block is clipped to the screen
   width, so a font that has not arrived cannot widen the page.
6. **One title search.** `src/whyfinder/serve/titles.py` is the Python twin of
   `web/src/lib/search.ts`. `/search`, the description parser's "like X" and bare titles all use it.
   Both twins are checked against `web/src/lib/__fixtures__/searches.json`, generated from the
   TypeScript twin.
7. **Blank text is refused.** `question` and `query` must contain a character other than a space,
   tab or line break (`pattern: "[^ \t\n\r]"`). The class is spelled out so the OpenAPI regex and
   the server read the same characters as blank, and the contract tests hold in both directions.

## Consequences

- A visitor on a poor connection gets a hand where they used to get an error. A failure that stays
  costs a note, not the page.
- A tab left open across a redeploy says to reload instead of hanging.
- The site and the API find the same games for the same words; a change to one twin fails the
  other's golden test until both agree.
- Clients that sent whitespace-only text now get 422 instead of an empty answer.
- Retries add up to 1.6 s before a lasting failure is reported, which is shown as the same "dealing"
  state the visitor already sees.

## Alternatives considered

- **A service worker that caches the model files:** offline use for free, but a stale cache after a
  data run could serve rows that no longer match `catalogue.json`. That is worse than a retry.
- **Retrying every failure, 404 included:** it delays a real error without a chance of success.
- **No cache cap, but clearing the cache on β changes:** a run at the export's β would rebuild rows
  it uses every time. An LRU keeps what is used and drops what is not.

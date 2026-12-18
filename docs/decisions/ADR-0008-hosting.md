# ADR-0008: Hosting: static demo on GitHub Pages, optional live API

- **Status:** Accepted (demo 2026-11-17; API settled by ADR-0019 on 2026-11-20; live mode 2026-11-23;
  the ask box static, a Space deploy kept ready, 2026-12-18)
- **Date:** 2026-11-17, amended 2026-11-23 and 2026-12-18
- **Deciders:** Robert Gerald Senasin

## Context

The demo must stay up for free; a live API is nice but not required.

## Options considered

1. GitHub Pages only (precomputed JSON)
2. Render
3. Fly.io
4. Hugging Face Spaces
5. Google Cloud Run

## Decision

Ship the demo as static JSON on GitHub Pages (works with no server). Decide the optional API host in M4 after checking current free-tier terms; record the choice and its limits here.

Since ADR-0015 the demo runs the glass-box engine itself in the browser, so GitHub Pages hosts the
whole live demo, not only precomputed results. `pages.yml` deploys after `ci` passes on `main` and a
health check loads the page, the slice and the model constants.

The API ships as a container image on GHCR with no always-on host (ADR-0019).

**Live mode** (amended 2026-11-23). The hosted demo stays static, but a visitor who runs the image
can point the demo at it with `?api=http://localhost:8000`. The last Words step of Under the hood
then shows the API's own sentences for the same pick, which a local model may have written
(ADR-0009), next to the browser's template and checker. The API allows the demo's origins by CORS,
answers the Private Network Access preflight so the public page may call localhost, and
`WHYFINDER_CORS_ORIGINS` changes the list. Nothing else in the demo calls the API, so no host is
needed and none is promised.

**The ask box stays static; a hosted API is ready** (amended 2026-12-18, #115). The ask box
(ADR-0023) was planned to be better on a server, with LSA beside BM25 and a model's wording. A
Hugging Face Docker Space was the host, chosen over Render and Fly.io because its free CPU tier had
16 GB of memory, which the catalogue's start-up indexing needed. Its first deploy was refused with
HTTP 402: Hugging Face now runs Docker and Gradio Spaces on paid plans only, and only static Spaces
stay free. So the demo stays on GitHub Pages, and the server-side retrieval moved into the
browser instead. The export ships the ask box's LSA space with the catalogue (ADR-0023), so the
browser fuses BM25 and LSA as the API does. Only a model's rewording still needs a server.

`space.yml` is kept and is run by hand, for an account with a paid plan. It fetches the served
catalogue, uploads the image's build context with the `HF_TOKEN` secret, passes optional model
settings as Space secrets, and waits until the Space reports the commit it was built from and
answers `/ask`. `pages.yml` points the ask box at the Space only if, at build time, the Space
reports a catalogue model on `/version`. Otherwise the site is built with no API, and nothing tries
to call one. When the API is configured but does not answer within 15 s, the browser answers and
says so.

## Consequences

The portfolio link never breaks, and the ask box needs no host. Live explanations for arbitrary
queries, and model-worded answers, depend on an API host, which today means a paid plan.
Model-written sentences need a local API and model, so the public page shows the template and the
checker, and links to the steps for the rest.

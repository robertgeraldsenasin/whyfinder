# Changelog

All notable changes are recorded here, following [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- The silver observatory (ADR-0027, #151, FR-29):
  - Behind the stars, a silver rete: an astrolabe's limb with its 24 hours, the tropics, the ecliptic and two bands of guilloché.
  - On the stage, a chart's frame whose graduations belong to the map: they slide as you pan and divide finer as you zoom, with hours in Roman numerals and degrees.
  - Silver plate borders on panels, silver rules under section labels, and names on the chart in an engraver's italic (IM Fell English).
  - The chart reads the pick you chose: cross-wires through it and a dart on each margin of the frame; Under the hood's sky is framed too (#157).
  - Dramatic effects behind one switch, in the top bar and in Settings: the rete turns, the dome's iris opens on each deal, a comet passes now and then, and the dealt card catches the light. On by default, remembered, and off while the device asks for reduced motion.

### Fixed

- Descriptions without commas are understood, on the site and in the API: "like portal 2 under $20", "co-op like portal 2 after 2015", "portal 2 co-op", "like portal 2 or terraria" and "like Portal 2 but free" each read as games, tags, a price and years instead of being left unresolved as a whole. A run of tags alone ("roguelike horror") stays as words for the ask box to weigh, and "from 2015 to 2020" reads as a range (#135).
- The API says when a description names no game, and what it could not read, instead of "none of these games is in the catalogue" (#136).
- On small phones the box's long placeholder ends in an ellipsis instead of being cut mid-word (#137).
- Two end-to-end helpers no longer wait out their timeout on a Skip button that the show has already removed (#138).

### Changed

- Exact title lookups use a map in both search twins instead of scanning every title (#134).
- The roadmap lists what v2.0.0 shipped and what is still open, and ticks the entailment metric that ADR-0009 measured (#139).
- Pull requests are made of small commits that each pass the checks, and are merged by rebase so every commit shows on main (#148).
- The README results, the model card and `results/` are v2.0.0's sealed test numbers on the Kaggle catalogue, where Whyfinder meets every ADR-0006 target (0.0628 NDCG@10 against popularity's 0.0211); the case study and paper draft say that their numbers are v1.1.0's (#126).

## [2.0.0] - 2026-12-20

A new catalogue and a new site. The models learn from Kaggle's 35.3 million Steam recommendations
to the end of 2022 instead of the 2018 UCSD reviews, and the site serves 13,146 games, releases up to
2026, from a model built offline that equals the Python build exactly. Ask in your own words, keep
your sky between visits and share it, react to each pick, and the site fails gently when the network
does. The data changed, so every number moved: the sealed test results for this release replace
v1.1.0's.

### Added

- Quality of life (ADR-0025, #122, FR-26 to FR-28, FR-23):
  - Your sky, hours, filters, hidden and saved games are remembered in this browser, and a returning visitor gets their hand at once.
  - Share your sky with a link (the phone's share sheet, or a copy); opening one can be undone with "Back to mine".
  - Title search forgives ™, punctuation, roman numerals, word order, initials and one typo: "dark souls 3", "gta v", "rdr2", "baldurs gate 3" and "civ 6" now find their game.
  - On a pick: Save for later, Not for me (hidden from later hands) and I've played it (joins your sky); Deal another hand and Back to the first hand.
  - A filters panel for price, release years and tags, with a live count.
  - Steam's review label and share on cards and in the detail.
  - Undo notes for removing a game, starting over, hiding and saving; Start over; `/` focuses the box.
- A changed sky keeps its hand on screen, marked out of date, instead of hiding it.
- The API's `/search` finds titles the way the site does, checked on shared goldens: "dark souls 3", "gta v" and "rdr2" now find their game there too (ADR-0026, #124).

- A redesign that puts the picks first (ADR-0024, #118, FR-22): one box adds a game or asks in your own words; the hand is ten art cards, each with its Steam art, rank and suit, closeness tier and the reason that carried it most ("Because you love Rust and Arma 3"); on phones and tablets, tabs for Your hand, Star map and Your sky sit under a short band of sky, and a pick opens in a sheet that stops below the band so its reason lines stay in view (from the side when the phone is held sideways), with previous and next, and closed by Esc, Back or a drag down. Starter hands, your sky, the ask box's answers and the inspect card show the games' art too; the catalogue now records where a newer game's header image is.
- The deal has the stage again (ADR-0024, #120): from Find until the Ace's confetti has fallen, the sky takes the screen on a phone and, by day, the night window opens to the whole page; Skip sits on the sky. Then the hand is dealt in card by card and, on a phone, the Ace's card turns over in its sheet.
- A light theme, Matinee (ADR-0024): System follows the device, with Light and Dark in Settings, set before the first paint. By day the sky is a night window on paper. axe finds no WCAG 2.1 AA violation on any view in either theme, the open sheet included.
- The served catalogue (ADR-0022, #112, FR-25): 13,146 games instead of 1,000 (13,138 when it shipped on v65 of the metadata). The model is built offline on every data run (EASE^R on the 12,000 most-played games, the graph and Π over all of them) and shipped as rows in shards. The site fetches only the rows of the games in your sky, so it no longer builds EASE^R to recommend, and scores, picks, attributions and counterfactuals equal the Python build's exactly, checked by a golden test. 1,146 games newer than the play data (1,138 on v65), with at least 2,000 Steam reviews each, reach you through their tags and studios and are marked as new. The sky draws stars by level of detail. Under the hood still replays the live build on the 1,000 most-played games. On validation the served model scores 0.0699 NDCG@10 against trending popularity's 0.0269 and popularity's 0.0200 (`results/validation/served-catalogue-2026-12-18.json`).
- The ask box (ADR-0023, #114, FR-24): ask in your own words ("cozy farming with friends, under $20"). Games are retrieved over their titles, tags, studios and descriptions (BM25, plus LSA on the API), fused with your taste by reciprocal rank fusion when your sky has games, and each answer is one sentence built only from what was retrieved: the words it matched and the exact share of its score from each of your games. `POST /ask` on the API may have an OpenAI-compatible model reword the sentences, under a checker that falls back to the template; the browser answers on its own when no API is reachable.
- The ask box retrieves by meaning in the browser too (ADR-0023, #115): the export ships its LSA space with the catalogue (`ask.json`, `ask.bin`: int8 term directions with a scale each, int8 game vectors, 2.7 MB fetched on the first question), and the browser fuses BM25 and LSA by RRF exactly as the API does, checked against the Python twin on a shared fixture. The API reads the same space instead of fitting its own.
- A question asked with an empty sky is fused with popularity (plays in the training window), so "open world racing" starts with Forza Horizon 5 rather than whichever small game repeats those words most (ADR-0023).
- `space.yml` deploys the API to a Hugging Face Docker Space, by hand: Docker Spaces need a paid plan since 2026, so the demo stays static (ADR-0008). The site uses the Space only if it serves the catalogue when the site is built; the Pages health check also checks the shipped LSA space.
- `whyfinder serve run --catalogue` serves the catalogue built offline; M, B and Π stay sparse rows (`core/rows.py`), so the API holds 13,000 games in a few megabytes.

- A bigger, newer catalogue (ADR-0021, #111): Kaggle's Game Recommendations on Steam (41M reviews to the end of 2022, of which 35.3M recommendations become interactions) and FronkonGames' Steam Games Dataset (155k games to December 2026, with descriptions, tags by votes and studios), selected by `data.source: kaggle`. The UCSD reviews stay as the source of player quotes. Kaggle archives are fetched at pinned versions with a token that never follows a redirect, and verified member by member; cleaning now factorises before hashing and sorts with one `lexsort`, so 41M rows fit a CI runner.
- The sky has zoom and recentre buttons in a corner of its band, and +, − and 0 do the same from the keyboard (#102, FR-22). On a touch screen two fingers pinch to zoom and pan, starting on bare sky or on a pick; a double tap on empty sky zooms in there. One finger still scrolls the page.

### Changed

- Generation, third round (ADR-0009, #99): an answer rejected for running past 60 words is retried as one sentence, held to one by the schema. llama3.1:8b, the default, falls back to the template for 5% of picks instead of 30%, and every model passes within two tries at least 95% of the time. gemma3:12b now judges entailment next to qwen2.5:7b, from a family none of the compared models belongs to; it calls 99% of the template sentences entailed and none contradicted, and finds 13% to 37% of model sentences contradicting the facts, including 37% for qwen2.5:1.5b, which qwen2.5:7b had judged the least contradictory. Model-written sentences stay opt-in.
- The demo and the API run on the 1,000 most-played games instead of 500, built from the recency-weighted co-occurrence of ADR-0020, so what is served is the model that is scored (#98, ADR-0015). The served games cover 60% of what validation users went on to play, against 45%; EASE^R builds in about 0.8 s in a browser. Model-written sentences and the retrieval labels stay measured on a frozen copy of the 500-game slice (`data/eval`).
- EASE^R and the graph's co-play edges learn from recency-weighted co-occurrence (ADR-0020, #97): each training interaction counts 0.5^(age/180 days), rescaled to a mean of 1, so pairs played lately outweigh pairs from years ago. Scoring is unchanged and attributions stay exact. On the gate's validation sample Whyfinder goes from 0.0470 to 0.0608 NDCG@10 and from 0.1313 to 0.1465 Recall@20, against popularity's 0.0450 and 0.0995, with more of the catalogue covered and less popular lists. The tuner searches the half-life first.

### Fixed

- A pinned Kaggle version that is no longer served (FronkonGames' v65 answered 404 on 2026-12-20) now fails the fetch with the current version and the versions Kaggle lists, instead of a bare 404; the metadata is pinned to v66, the only version Kaggle lists, and the served catalogue was rebuilt from it (ADR-0021, #130).
- Failing well (ADR-0026, #124, NFR-11):
  - A question, a hand or the check that fails after loading shows a note with "Try again" instead of replacing the page with "The sky did not load".
  - A worker that fails to load or dies fails every waiting call with "Reload the page", instead of leaving the page on "Setting the stage".
  - Model files are fetched twice more after a dropped connection, 408, 429 or 5xx; a failed shard or ask index is fetched again by the next action instead of failing it for good.
  - A missing `model.json` or `demo-slice.json` says which file and why, instead of "Unexpected token '<'".
  - The catalogue engine keeps its 96 most recently used dense rows instead of every row it builds, so the β slider no longer grows the tab without bound.
  - On a 360 px phone the sky is as wide as the screen: the canvases follow the page when it narrows after the first paint, and the title can no longer widen it.
  - A `question` or `query` of only spaces, tabs or line breaks is 422, not an empty answer.
  - `data/split.py` type-checks with the newer pandas-stubs (#109).
- On a phone the sky could get stuck (#102): it had no pinch, so after framing your picks there was no way to zoom out, and a page pinch-zoomed from a panel could not be pinched back out over the sky, which fills most of the screen. A pinch on the sky now zooms the sky, and while the page itself is zoomed the sky hands pinches back to the browser.
- Choosing another pick no longer throws away your zoom: the camera keeps where you put it and pans (zooming out only if it must) to bring the pick and its reasons into view. New picks, a changed sky, or turning the phone fit the stars to the band again, measured on each axis so a short, wide band and a tall one both fit.
- A tapped star near the right or bottom edge opened its card partly off the screen; the card now flips to the star's other side and stays inside the window. Stars and labels no longer draw over the header when zoomed in.
- `llm.yml` kept a 7-8B generator and two judges in memory at once, past the runner's 16 GB, and the job was killed; Ollama now keeps one model loaded, fill mode keeps its cache when a run dies, and the step resumes after Ollama drops a connection.
- The claim checker missed a game outside the facts whose title extends an allowed one: with "The Binding of Isaac" in the history, "The Binding of Isaac: Rebirth" passed, because allowed titles were blanked out of the sentence first. Both checkers (Python and the browser twin) now match every title longest first, allowed or not; the shared cases cover it, and every cached generation's verdict is unchanged.
- The Python model behind the goldens and the API blended without the top-500-per-row cut that the browser engine and the evaluation harness apply. It cut nothing on a 500-game slice, so nothing showed until the slice grew; it applies the cut now.

### Known limitations

- The play data ends in 2022. The 1,146 newer games reach you through their tags and studios only, and are marked as new.
- Player quotes still come from the 2018 UCSD reviews, so games released since have none.
- The retrieval grades for #33 still need two people; until then retrieval quality is not measured against labels.
- Model-written sentences stay opt-in, on the judge's reading from v1.1.0.
- The API's Hugging Face Space needs a paid plan, so the live demo is static: the ask box answers in the browser with templates.

## [1.1.0] - 2026-11-28

Mostly measurement. Model-written sentences get a second round and a judge that reads them, the
retrieval labels get everything except the grades, and the HNSW graph is tested at 17 times the
demo's size. One checker gap is closed. The ranking model is unchanged, so the sealed test numbers
stand.

### Added

- An entailment judge for model-written sentences (06_RAG, ADR-0009): qwen2.5:7b labels each served sentence entailed, neutral or contradicted against all the facts, and labels the template sentences of the same picks as a control for its own error. Judgments are cached and replayed in CI like generations. An NLI cross-encoder was tried first and dropped: it called 91% of the template sentences neutral.
- The HNSW benchmark at scale (FR-15): on 99,693 sentences from the full review corpus the hand-written graph reaches recall@10 of 0.963 at efSearch 64 against hnswlib's 0.957, building in 307 s against 11 s (`docs/evidence/hnsw-bench.md`; `bench.yml`, dispatch only).
- A labelling kit for review retrieval (#33): 150 (pick, aspect) queries sampled the way grounding asks them, with all 12 of each pick's reviews to grade 0-2 (`data/labels/retrieval.csv`), a guide with examples from the sheet (`docs/labelling/retrieval.md`), and `whyfinder rag labels score`, which reports Cohen's kappa over 30 double-labelled queries and Recall@5 and nDCG@5 for BM25, the LSA vectors and their fusion. The grades themselves still need people.

### Changed

- Generation, second round (ADR-0009): facts are listed as data rows under one heading per kind, a model writes at most two sentences that end with a full stop, and the pinned patterns leave generous room, with length left to the checker's 60-word limit. On 60 picks copying falls to 3% or less for every model but qwen2.5:7b (18%; llama3.2:3b used to copy half), and cut-offs to 4% or less from 3B up; the judge finds 8% to 20% of model sentences contradicted against 4% for the template. The default model is now llama3.1:8b, entailed as often as the template when it speaks. Model-written sentences stay opt-in.
- The full-corpus review index is dropped: the API serves the demo slice (ADR-0019), whose review export the served index already covers. ADR-0010 records the decision.

### Fixed

- When Ollama stops a model stuck repeating a token, that answer now fails like any other (retry, then the template) instead of ending the evaluation, and Ollama's own error text is reported.
- The claim checker missed an outside game named without its trademark sign ("Call of Duty: Black Ops" for "Call of Duty®: Black Ops"), and flagged a liked game written that way as not named. Both checkers (Python and the browser twin) now compare titles with and without ® ™ ©, and the shared cases cover both directions.

### Known limitations

- Whyfinder still does not beat popularity on NDCG@10 (0.0447 against 0.0454), the one ADR-0006 target missed.
- The retrieval grades for #33 still need people; until then retrieval quality is not measured against labels.
- Model-written sentences contradict the facts in 8% to 20% of cases by the judge's reading, against 4% for the template, so they stay opt-in. The judge itself calls a third of the faithful template sentences something other than entailed; only its larger gaps carry weight.

## [1.0.0] - 2026-11-23

The first complete release: the v0.2.0 model, unchanged and scored again on the sealed test set,
with checked sentences, the last step of Under the hood, a live API mode and the write-ups.

### Added

- Grounded generation (FR-16, FR-17, ADR-0009). A local model through Ollama writes one sentence per numbered fact (the top attributions, the counterfactual set, review quotes). The schema sent with each prompt pins every sentence to its fact while the model decodes: the liked game's exact title, the listed percentage or none, a quote copied word for word. Code attaches the evidence, the checker verifies every sentence, the model gets one retry, and then the template sentences take over. Generations are cached and replayed in CI.
- The generation study (`whyfinder rag eval`, `results/validation/rag-eval-*.json`): on 60 validation picks, free sentences passed within two tries at most 32% of the time; pinned, llama3.2:3b keeps 99.4% of its claims on the first try and never falls back, so it is the default model. The report also counts sentences cut off by the length bound (8%) and sentences that only restate a fact (53%).
- Under the hood step 8, grounded words (FR-22): for the selected pick, the numbered facts, the sentences built from them, the checker's verdict, and three sentences with the slips free models made, each with the checker's reasons. The checker, facts and template are ported to TypeScript and held to the same shared cases as Python (`web/src/lib/__fixtures__/claims.json`).
- Live mode (ADR-0008): open the demo with `?api=<url>` and step 8 also shows a running API's own sentences for the same pick. The API allows the demo's origins by CORS (`WHYFINDER_CORS_ORIGINS` overrides them) and answers the Private Network Access preflight.
- The sealed test results in `results/` and the README with the ADR-0006 targets, a model card (`docs/model-card.md`), a case study (`docs/case-study.md`), a paper draft (`docs/paper/whyfinder.md`) and a demo GIF recorded from the real build in CI.
- A benchmark of the hand-written HNSW against hnswlib (FR-15): equal recall@10 at every efSearch (0.999 against 0.994 on the review quotes at efSearch 64), about 20 times fewer queries per second and a 30 times slower build in pure Python (`docs/evidence/hnsw-bench.md`).

### Changed

- The architecture view shows retrieval, the checked words, the API, the gate and the sealed release as built.
- `release.yml` also tags the API image with the release version, so `ghcr.io/robertgeraldsenasin/whyfinder-api:1.0.0` is the released commit (`latest` keeps following main).

### Known limitations

- Whyfinder does not beat popularity on NDCG@10 (0.0447 against 0.0454, p = 0.78), the one ADR-0006 target missed. It does beat it on Recall@20 and recommends from 30% of the catalogue against popularity's 0.7%.
- Model-written sentences are faithful but often only restate the facts, so the demo and the API serve the template sentences unless a model is configured.
- Retrieval is not yet measured against labelled queries (#33), the review index covers the demo's 6,000 quotes rather than the full corpus, and there is no entailment metric for generated sentences.
- The API serves the 500-game demo slice (ADR-0019) and has no hosted instance; live mode needs a copy running locally.

## [0.2.0] - 2026-11-20

### Changed

- Tuned on full-data validation (5,000 users, 8,000 games; `results/validation/tune-2026-11-19.json`): blend β 0.5 → 0.25, DPP θ 2 → 1, item-kNN shrinkage 10 → 50, iALS reg 0.01 → 0.1 and α 10 → 5. The demo's model and goldens are rebuilt from them.
- ADR-0006 accepted with the real baselines: the diversity target is now a share of the ILD headroom (relevance-only lists already reach 0.81), and the explanation checks run on 1,000 users with a deletion margin of 0.02.
- Proved the quality gate fails a deliberately worse model (PR #74; `docs/evidence/gate-proof.md`).

### Added

- Review retrieval (FR-14, FR-15, ADR-0010), hand-written: a tokenizer and chunker, BM25 with the Lucene IDF, LSA vectors from a randomized SVD, an HNSW graph and reciprocal rank fusion. The API indexes the demo's 6,000 review quotes at start-up, adds `GET /reviews`, and `/explain` now quotes reviews of the pick that mention what it shares with your top game. The claim checker (FR-17) also rejects quotes that are not verbatim spans of the pick's reviews and sentences that name games outside the pick and the history.
- iALS explanations (FR-11, #25): exact attributions for the rival and counterfactuals whose re-scoring uses Sherman–Morrison downdates instead of fresh solves, checked against a fresh solve to 1e-8 (`explain/ials.py`).
- EASE's peak memory is logged in every evaluation report and shown in the gate comment (FR-05, ADR-0004).
- `whyfinder results` also scores every ADR-0006 target on the sealed test report (paired bootstrap; Holm over the two popularity tests) into `results/targets/test.json`, and the README gains a met/not-met table generated from it (#20).
- The REST API (FR-21, ADR-0019): `POST /recommend`, `POST /explain`, `GET /search`, `GET /healthz` and `GET /version`, serving the same model as the live demo, so the picks and their reasons agree.
  - a taste is liked Steam app IDs, a description in the demo's words, or both; the API's parser is the demo's twin and both are tested on the same cases;
  - `/explain` returns the exact attributions (EASE and graph parts), the irreducible counterfactual, the graph paths and template claims checked against the attributions;
  - errors are `application/problem+json`; bodies are capped at 16 KB; 30 requests a minute per client on `/explain` and 120 on the rest; inputs are strict, so the server rejects exactly what the schema rejects;
  - `docs/openapi.json` is committed and a test fails if it drifts (`whyfinder serve openapi`); Schemathesis checks the running app against it;
  - `whyfinder serve run`, and a Docker image (`docker/Dockerfile.api`) that CI builds and smoke-tests on every PR and pushes to GHCR from `main`.

- Describe what you want (FR-18, FR-23): "like Portal 2, co-op, under $20, after 2012" adds the named games to your sky and sets tag, price and release-year filters, shown as removable chips; anything not understood is said back. Filters remove games before the shortlist, so no pick can break one; a short or empty hand says which filters are responsible. The parser is deterministic (`web/src/lib/query.ts`) and keeps titles with commas whole.

- Evaluation and the quality gate (M1: FR-04, FR-09, FR-19, FR-20):
  - baselines: popularity and item-kNN (cosine with shrinkage, top 100 per game), checked against the dense formula;
  - iALS, the latent-factor rival, hand-written with an exact Cholesky solver and a batched, warm-started conjugate-gradient solver; checked against the dense normal equations and the dense objective, and its loss falls every sweep;
  - per-user metrics: NDCG@10, Recall@20, MRR, catalogue coverage@10, intra-list diversity@10 and average recommendation popularity@10;
  - paired bootstrap of the mean difference with a non-inferiority p-value, and Holm–Bonferroni across the gated metrics;
  - `whyfinder eval` (every model on the same held-out users; the test split refuses to run outside a release), `whyfinder gate` and `whyfinder results`;
  - `whyfinder tune` and the manual `tune.yml` workflow: fixed-budget grids on validation for EASE^R's λ, item-kNN's shrinkage, iALS's regularisation and confidence, the blend's β and DPP's θ (the highest diversity within 0.005 NDCG@10 of the blend);
  - explanation checks on each user's first pick (05_EXPLAINABILITY.md): additivity and counterfactual validity must hold for every user; the deletion test (removing the three most-attributed games pushes the pick down further than three random ones) and the greedy-versus-exact minimality gap are gated non-inferior; a shuffled-model rank correlation is reported as a sanity check;
  - `quality-gate.yml` runs on every model PR against main on the CI subsample and keeps one PR comment up to date; `release.yml` scores the sealed test set on a tag; the nightly job reports validation numbers; the data pipeline gains an `eval_valid` stage.

- Unmasked, the demo's new design language (ADR-0018, FR-22):
  - a stage at night in crimson, bone and ink, with violet for the graph; Anton poster type, Prata for names, Comic Relief for what players wrote;
  - the ten picks are dealt as a hand of cards, Ace to 10, and each card's suit says which part of the model carried it (hearts: players in common; clubs: tags and studios), computed from the exact attributions;
  - the pick is a card face with the Steam art, the closeness tier stamped on it and a line saying how much of the score its suit carried;
  - the deal: a spotlight lock-on, cards that turn over as they fall and burst into their stars, comic impact frames with halftone, a burst and confetti for the Ace;
  - a centred title screen with an admission-ticket search and four starter hands fanned like cards;
  - sounds for dealing a card and a short brass flourish for the Ace;
  - screenshots of every view, desktop and phone, kept by CI (`npm run screens`).

- Review evidence (`whyfinder export reviews`, DVC stage `export_reviews`):
  - community terms per game, by log-odds with an informative Dirichlet prior;
  - twelve specific, positive quotes of at most 25 words, chosen to cover the game's neighbour games so the demo can quote players who also played yours.
- Starfall, a new design language for the demo (ADR-0017):
  - midnight sky, gold and violet; Prata for the slashed wordmark and titles, Josefin Sans for the interface, Cutive Mono for player quotes; cut-corner frames and slanted buttons;
  - picks fall into the sky with beams, impact frames, shockwaves, embers and shake;
  - the sky recolours by closeness (√ of the relative score, five named tiers, three colour modes);
  - synthesized sound effects;
  - settings for colours, sound and impact effects.
- Pick panel with Steam art and store link, exact shares, bridge quotes, shared community terms, the counterfactual and how the pick connects to your games.

### Changed

- The light theme is retired; ADR-0013's palette and type are superseded by ADR-0017.
- Starfall's palette, type, frames and fall visuals are superseded by Unmasked (ADR-0018); saved colour settings carry over. Cutive Mono is no longer used.

## [0.0.1] - 2026-11-17

M0 Foundation: the repository, the data pipeline and its first full run, and the live star-atlas demo
(<https://robertgeraldsenasin.github.io/whyfinder/>).

### Added

- Project scaffold: uv package `whyfinder`, CLI, CI (ruff, mypy strict, import-linter, pytest + coverage).
- Specification (docs/spec 00–12), 14 decision records, roadmap, risks, backlog and the Star Atlas design system.
- ADR-0015 (live glass-box engine in the browser, built alongside the core) and ADR-0016 (cinematic motion); demo-track issues in the backlog.
- Data pipeline (M0): checksummed fetch, streaming parser, cleaning with Pandera contracts, k-core, global time split with a cold-start set, the training matrix, the pinned CI subsample, `data/stats.json`; DVC stages and the manual `data.yml` workflow that runs it on GitHub and publishes `data-ci-v1`.
- First full data run recorded; ADR-0002 and ADR-0003 accepted.
- Glass-box core on the demo slice: EASE^R, the game graph, PageRank by forward push (synchronous rounds), the blend, DPP re-ranking, exact attributions, greedy and exact counterfactuals, "related by" paths, each with an oracle or property test.
- `whyfinder export demo` and `whyfinder export model`; the TypeScript engine in `web/src/engine/` reproduces the Python goldens (Vitest).
- Star Atlas web demo: Discover, Under the hood and Architecture views; Playwright + axe in CI; deployed to GitHub Pages by `pages.yml` with a health check.
- `docs/guide/IMPLEMENTATION.md`: the step-by-step build guide.
- `tidy-text` workflow: keeps owner-written issue and pull request text free of appended tool footers.

### Fixed

- HTML entities (including doubly escaped ones) in game titles, developers, publishers and tags.

[Unreleased]: https://github.com/robertgeraldsenasin/whyfinder/compare/v2.0.0...HEAD
[2.0.0]: https://github.com/robertgeraldsenasin/whyfinder/compare/v1.1.0...v2.0.0
[1.1.0]: https://github.com/robertgeraldsenasin/whyfinder/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/robertgeraldsenasin/whyfinder/compare/v0.2.0...v1.0.0
[0.2.0]: https://github.com/robertgeraldsenasin/whyfinder/compare/v0.0.1...v0.2.0
[0.0.1]: https://github.com/robertgeraldsenasin/whyfinder/releases/tag/v0.0.1

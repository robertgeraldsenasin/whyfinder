# Decision records

Architecture decision records in the Hasik format (context, options, decision, consequences). A decision changes only through a new ADR that supersedes the old one.

| ADR | Decision | Status |
| --- | --- | --- |
| [0001](ADR-0001-python-core-hand-written-algorithms.md) | Python core, hand-written algorithms, libraries as oracles | Accepted |
| [0002](ADR-0002-interactions-and-time-split.md) | Interactions from dated reviews, global time split | Accepted (confirmed in M0) |
| [0003](ADR-0003-pipeline-and-data-versioning.md) | DVC pipeline without a remote; data runs on GitHub Actions; CI uses a pinned subsample | Accepted |
| [0004](ADR-0004-item-cap-and-confidence.md) | Item cap for EASE^R and confidence weighting | Proposed |
| [0005](ADR-0005-gate-statistics.md) | Quality gates: paired bootstrap non-inferiority, sealed test set | Accepted |
| [0006](ADR-0006-targets-and-margins.md) | Success targets and gate margins | Accepted (baselines recorded) |
| [0007](ADR-0007-glass-box-blend.md) | Glass-box blend: EASE^R + Personalized PageRank, iALS as rival | Accepted |
| [0008](ADR-0008-hosting.md) | Hosting: static demo on GitHub Pages, optional live API | Accepted (API: see 0019) |
| [0009](ADR-0009-llm-runtime.md) | LLM: local model through Ollama, cached in CI | Accepted |
| [0010](ADR-0010-retrieval.md) | Retrieval: hybrid BM25 + dense on our own HNSW, merged by RRF | Accepted (dense side: LSA) |
| [0011](ADR-0011-dpp-reranking.md) | DPP re-ranking for variety | Accepted |
| [0012](ADR-0012-counterfactual-guarantees.md) | Counterfactual search modes and guarantees | Accepted |
| [0013](ADR-0013-design-language.md) | Design language: Star Atlas | Superseded by 0017 (palette, type, themes), then 0018 |
| [0014](ADR-0014-name.md) | Name: Whyfinder | Accepted |
| [0015](ADR-0015-live-engine-demo.md) | A live glass-box engine in the browser, built alongside the core | Accepted |
| [0016](ADR-0016-cinematic-motion.md) | Cinematic motion for the Star Atlas | Accepted (extended by 0017) |
| [0017](ADR-0017-starfall.md) | Starfall: a celestial redesign with impact, evidence and sound | Accepted (palette, type and frames superseded by 0018) |
| [0018](ADR-0018-unmasked.md) | Unmasked: a theatrical redesign, with the picks dealt as cards | Accepted |
| [0019](ADR-0019-api-on-the-demo-slice.md) | The API serves the demo-slice model and ships as an image | Accepted |
| [0020](ADR-0020-recency-weighted-cooccurrence.md) | Recency-weighted co-occurrence for EASE^R and the co-play edges | Accepted |
| [0021](ADR-0021-kaggle-catalogue.md) | The Kaggle catalogue: 41M recommendations to 2022, metadata to 2026 | Accepted |
| [0022](ADR-0022-served-catalogue.md) | The served catalogue: a model built offline, rows fetched on demand | Accepted |
| [0023](ADR-0023-ask-box.md) | The ask box: retrieval over the catalogue, fused with taste, grounded answers | Accepted |
| [0024](ADR-0024-sky-and-hand.md) | Sky and hand, organised: art cards, a band of sky, a sheet, and a light theme | Accepted |
| [0025](ADR-0025-quality-of-life.md) | Quality of life: memory, sharing, forgiving search, feedback on picks | Accepted |
| [0026](ADR-0026-failing-well.md) | Failing well: retries, notes instead of a blank page, one search for site and API | Accepted |
| [0027](ADR-0027-silver-observatory.md) | The silver observatory: an engraved sky, silver ornament, and dramatic effects you can turn off | Accepted |

New ADR: copy [ADR-template.md](ADR-template.md), take the next number, open a PR labelled `type:docs`.

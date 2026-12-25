<p align="center">
  <img src="docs/design/logo.svg" width="96" alt="Whyfinder logo: four stars joined in a Y">
</p>

<h1 align="center">Whyfinder</h1>
<p align="center"><b>Find your next game. Know why.</b></p>

<p align="center">
  <a href="https://github.com/robertgeraldsenasin/whyfinder/actions/workflows/ci.yml"><img src="https://github.com/robertgeraldsenasin/whyfinder/actions/workflows/ci.yml/badge.svg" alt="ci"></a>
  <img src="https://img.shields.io/badge/python-3.12%20%7C%203.13-1f6feb" alt="Python 3.12 and 3.13">
  <img src="https://img.shields.io/badge/license-MIT-0e8a16" alt="MIT licence">
</p>

Whyfinder recommends Steam games and shows, in a form you can check, **why** it picked each one.
Every reason is the model's actual reason, computed exactly, and CI proves every change keeps it that
way.

> **Live demo:** <https://robertgeraldsenasin.github.io/whyfinder/>: 13,146 Steam games, releases up to
> 2026, from a model built offline whose rows your browser fetches for your games
> ([ADR-0022](docs/decisions/ADR-0022-served-catalogue.md)). Ask in your own words ("cozy farming with
> friends, under $20") and every answer says what it matched
> ([ADR-0023](docs/decisions/ADR-0023-ask-box.md)); *Under the hood* replays the engine on your picks.
> On a phone, your hand is a list of art cards under a band of sky, and a pick opens in a sheet that
> keeps its reasons in view; light and dark follow your device
> ([ADR-0024](docs/decisions/ADR-0024-sky-and-hand.md)).
>
<p align="center">
  <img src="docs/design/demo.gif" width="720" alt="A recording of the demo: typing 'like Portal 2, co-op, under $20', ten picks dealt as cards beside the sky, an engraved chart with a silver rete turning behind its stars, then the second pick, Among Us, saved for later and read down to its exact shares and the tags it shares with Portal 2">
</p>

> **Status:** [v2.0.0](https://github.com/robertgeraldsenasin/whyfinder/releases/tag/v2.0.0) is out:
> the glass-box recommender on the Kaggle catalogue, with exact explanations and their checks, the
> served catalogue of 13,146 games, the ask box, the quality gate, review retrieval, checked sentences
> (model-written ones opt-in, [ADR-0009](docs/decisions/ADR-0009-llm-runtime.md)), a REST API and the
> demo, scored once on a sealed test set (below; [model card](docs/model-card.md),
> [case study](docs/case-study.md), [paper draft](docs/paper/whyfinder.md)).
> What is still open: the known limitations in the [CHANGELOG](CHANGELOG.md) and the [roadmap](docs/plan/ROADMAP.md).

## How it works

| Layer | What it does | Spec |
| --- | --- | --- |
| **Glass-box blend** | EASE^R (closed-form item-item model) + Personalized PageRank over a game–tag–developer–co-play graph, blended into one item-item matrix | [04 §A2–A5](docs/spec/04_ALGORITHMS.md) |
| **Exact reasons** | Both models are additive over your history, so "42% from Dead Cells" is exact, and the smallest set of your games that removes a pick is found by re-scoring, not guessing | [05](docs/spec/05_EXPLAINABILITY.md) |
| **Variety** | DPP greedy MAP re-ranking keeps the top 10 from being ten copies of one game; picks kept for variety say so | [04 §A6](docs/spec/04_ALGORITHMS.md) |
| **Grounded words** | Hybrid BM25 + dense retrieval (hand-written HNSW) over reviews; a local LLM may only voice the exact reasons; a claim checker rejects anything unverifiable | [06](docs/spec/06_RAG.md) |
| **The rival** | iALS, a latent-factor model the glass-box blend must match | [04 §A3](docs/spec/04_ALGORITHMS.md) |
| **Gates** | Paired-bootstrap non-inferiority on ranking, explanation and RAG metrics for every PR; a sealed test set scored only at release | [07](docs/spec/07_EVALUATION.md) |
| **Served catalogue** | The blend built offline over 13,146 games, newer ones reached through tags and studios, shipped as rows in shards; the browser fetches only your games' rows and scores, re-ranks and explains exactly as the Python build does | [ADR-0022](docs/decisions/ADR-0022-served-catalogue.md) |
| **Ask box** | Retrieval-augmented, in your browser: your words retrieve games (BM25 and an LSA space shipped with the catalogue, over titles, tags, studios and descriptions), the ranking is fused with your taste, and each answer is a sentence built only from what was retrieved | [ADR-0023](docs/decisions/ADR-0023-ask-box.md) |
| **Live demo** | The same glass-box engine, ported to TypeScript and golden-matched to Python, in your browser; *Under the hood* replays its build live on the 1,000 most-played games | [ADR-0015](docs/decisions/ADR-0015-live-engine-demo.md) |

Architecture (C4 diagrams): [docs/spec/08_ARCHITECTURE.md](docs/spec/08_ARCHITECTURE.md).
Design language ("Unmasked"): [docs/spec/11_DESIGN_SYSTEM.md](docs/spec/11_DESIGN_SYSTEM.md).
Decisions: [docs/decisions/](docs/decisions/README.md).

## Quick start

```bash
uv sync --group dev        # Python 3.12+
make verify                # lint, format, types, import boundaries, tests
uv run whyfinder --help    # data pipeline and exports
cd web && npm ci && npm test && npm run dev   # browser engine vs Python goldens, then the demo
```

`uv run dvc repro` rebuilds the data pipeline and the validation numbers from the raw files; the
test-set numbers come only from `release.yml`, the one place the sealed split is read.

### The API

The demo needs no server: the ask box retrieves by words and by meaning in your browser. The API
adds model-worded answers and live explanations. `space.yml` deploys it to a Hugging Face Docker
Space by hand, which needs a paid Hugging Face plan, and the site uses it once it answers
([ADR-0008](docs/decisions/ADR-0008-hosting.md)). To run it yourself:

```bash
uv sync --group serve
uv run whyfinder serve run --catalogue web/public/data/catalogue   # http://127.0.0.1:8000/docs
docker run -p 8000:8000 ghcr.io/robertgeraldsenasin/whyfinder-api
```

The catalogue comes from the CI release named in `data/ci-release` (`catalogue.tar.gz`); without
`--catalogue` the API serves the 1,000-game slice and `/ask` answers 503.

```bash
curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question": "cozy farming with friends, under $20", "liked_game_ids": ["413150"]}'
curl -s localhost:8000/recommend -H 'content-type: application/json' \
  -d '{"query": "like Portal 2, co-op, under $20"}'
curl -s localhost:8000/explain -H 'content-type: application/json' \
  -d '{"liked_game_ids": ["620", "49520", "500"], "game_id": "440"}'
```

`/explain` returns the exact attributions, the counterfactual, graph paths and checked sentences,
some quoting players' reviews of the pick. With the API running, open the demo with
`?api=http://localhost:8000` and the last step of Under the hood shows the API's sentences for the
same pick beside the browser's. Endpoints, errors and limits:
[docs/spec/12_API.md](docs/spec/12_API.md); the OpenAPI document is [docs/openapi.json](docs/openapi.json).

## Results

The sealed test split is read only by `release.yml`; the tables below are generated from what it
wrote to [`results/`](results/) for [v2.0.0](https://github.com/robertgeraldsenasin/whyfinder/releases/tag/v2.0.0),
on the Kaggle catalogue (ADR-0021): models trained on play before 2022-01-04 and the 8,000
most-played games, 20,000 test users scored on the games they played after 2022-07-09. Whyfinder
meets every ADR-0006 target, including the one v1.1.0 missed on the 2018 data: it scores about three
times popularity's NDCG@10 (0.0628 against 0.0211). EASE^R alone is level with the blend on accuracy
(0.0647 against 0.0642, inside each other's intervals). What the blend and the DPP add is variety
(ILD@10 0.862 against EASE^R's 0.819) and reach: 36.5% of the catalogue appears in Whyfinder's top 10
across users, against EASE^R's 29%. The served catalogue's own validation report is
[`results/validation/served-catalogue-2026-12-21.json`](results/validation/served-catalogue-2026-12-21.json).
v1.1.0's numbers on the 2018 UCSD data stay with [its release](https://github.com/robertgeraldsenasin/whyfinder/releases/tag/v1.1.0).

<!-- results:start -->
| Model | coverage_at_10 | ild_at_10 | mrr | ndcg_at_10 | recall_at_20 |
| --- | --- | --- | --- | --- | --- |
| blend | 0.3765 [0.3765, 0.3765] | 0.8109 [0.8102, 0.8118] | 0.0712 [0.0685, 0.0739] | 0.0642 [0.0618, 0.0666] | 0.1716 [0.1666, 0.1761] |
| ease | 0.2895 [0.2895, 0.2895] | 0.8188 [0.8181, 0.8196] | 0.0719 [0.0693, 0.0746] | 0.0647 [0.0622, 0.0671] | 0.1749 [0.1700, 0.1795] |
| ials | 0.1345 [0.1345, 0.1345] | 0.8049 [0.8041, 0.8057] | 0.0545 [0.0522, 0.0568] | 0.0474 [0.0454, 0.0494] | 0.1288 [0.1247, 0.1328] |
| itemknn | 0.3757 [0.3757, 0.3757] | 0.7843 [0.7834, 0.7853] | 0.0536 [0.0513, 0.0559] | 0.0467 [0.0446, 0.0488] | 0.1252 [0.1212, 0.1292] |
| popularity | 0.0036 [0.0036, 0.0036] | 0.7806 [0.7804, 0.7809] | 0.0244 [0.0230, 0.0260] | 0.0211 [0.0198, 0.0224] | 0.0636 [0.0608, 0.0666] |
| ppr | 0.6663 [0.6663, 0.6663] | 0.7300 [0.7284, 0.7315] | 0.0311 [0.0294, 0.0329] | 0.0265 [0.0250, 0.0280] | 0.0722 [0.0692, 0.0754] |
| whyfinder | 0.3650 [0.3650, 0.3650] | 0.8617 [0.8612, 0.8622] | 0.0707 [0.0680, 0.0734] | 0.0628 [0.0605, 0.0652] | 0.1714 [0.1664, 0.1761] |

_Sealed test set, 95% bootstrap intervals._
<!-- results:end -->

<!-- targets:start -->
| Target (ADR-0006) | Result | Evidence |
| --- | --- | --- |
| Blend non-inferior to iALS on NDCG@10 (δ = 0.005) | met | 0.0642 vs 0.0474, Δ +0.0168 (95% CI +0.0147, +0.0188), p = 0.000 |
| Whyfinder beats popularity on NDCG@10 (p < 0.05, Holm over two) | met | 0.0628 vs 0.0211, Δ +0.0417 (95% CI +0.0392, +0.0442), p = 0.000 |
| Whyfinder beats popularity on Recall@20 (p < 0.05, Holm over two) | met | 0.1714 vs 0.0636, Δ +0.1078 (95% CI +0.1026, +0.1126), p = 0.000 |
| DPP closes ≥ 10% of the ILD@10 headroom at an NDCG@10 cost ≤ 0.005 | met | ILD@10 0.8109 → 0.8617, 26.9% of the headroom; NDCG@10 0.0628 vs 0.0642, Δ -0.0014 (95% CI -0.0021, -0.0007), p = 0.000 |
| Attributions sum to the score (share of picks) | met | 1.0000 |
| Counterfactuals valid (share of picks) | met | 1.0000 |
| Deletion test ≥ 95% of users | met | 0.9799 |

_Sealed test set, 20,000 users, paired bootstrap._
<!-- targets:end -->

**Evidence:** the gate failing a deliberately worse model ([docs/evidence/gate-proof.md](docs/evidence/gate-proof.md)),
the hand-written HNSW against hnswlib ([docs/evidence/hnsw-bench.md](docs/evidence/hnsw-bench.md)),
validation tuning ([results/validation/](results/validation/)).

## Data and citation

Play data from Kaggle's [Game Recommendations on Steam](https://www.kaggle.com/datasets/antonkozyriev/game-recommendations-on-steam)
(Anton Kozyriev, CC0) and game metadata from the [Steam Games Dataset](https://www.kaggle.com/datasets/fronkongames/steam-games-dataset)
(Fronkon Games, MIT), since [ADR-0021](docs/decisions/ADR-0021-kaggle-catalogue.md). Player quotes and the
v1 results come from the UCSD McAuley Lab's Steam data (<https://cseweb.ucsd.edu/~jmcauley/datasets.html>).
Everything is downloaded by script and never redistributed. Please cite the dataset papers listed in
[CITATION.cff](CITATION.cff).

## License

MIT © 2026 Robert Gerald Senasin

# Model card: Whyfinder v2.0.0

Format after Mitchell et al., FAT* 2019. Every number below comes from `results/` (the sealed test
set, scored by `release.yml` for v2.0.0 on the Kaggle catalogue), from the reports `release.yml`
attached to the [v2.0.0 release](https://github.com/robertgeraldsenasin/whyfinder/releases/tag/v2.0.0)
(`eval-test.json`, `eval-cold-test.json`), or from `results/validation/` (validation users only).
v1.1.0's card, on the 2018 UCSD data, is in that tag's tree.

## Model

- **Recommender:** a glass-box blend M = β·B/c_B + (1 − β)·Π/c_Π of EASE^R (λ = 500) and
  Personalized PageRank over a game–tag–developer–publisher–co-play graph, β = 0.25. EASE^R and the
  co-play edges learn from recency-weighted co-occurrence: a play's weight halves every 180 days
  before the train cut-off (ADR-0020). Each row of M keeps its 500 largest entries; for evaluation
  EASE is capped at the 8,000 most-played games (ADR-0004). The top 10 are re-ranked by a DPP
  (θ = 1, 100 candidates).
- **Served catalogue (ADR-0022):** the same blend built offline over 13,146 games. EASE^R covers
  the 12,000 most-played; the graph and Π cover all of them, so 1,146 games newer than the play data
  are reached through their tags and studios. Rows keep 100 entries. On validation it scores 0.0699
  NDCG@10 against popularity's 0.0200 (`results/validation/served-catalogue-2026-12-21.json`).
- **Rival:** iALS with 64 factors, reg 0.1, α 5.
- **Baselines:** popularity, item-kNN (shrinkage 50), EASE alone, PPR alone.
- **Settings** were tuned on validation users of the 2018 data, with the recency grid
  (`results/validation/tune-2026-12-04.json`), and kept for the Kaggle catalogue without tuning
  again.

## Intended use

Suggesting Steam games to a player from games they liked, each pick with its exact reasons: how
much each liked game contributed, the smallest set of liked games whose removal drops the pick, and
the graph paths behind it. Not for ranking people, moderating content or judging game quality.

## Data

Kaggle's Game Recommendations on Steam (antonkozyriev, version 28, CC0): 41,154,794 reviews from
14.3 M users on 50,872 games to the end of 2022, each with the hours played and the date. The
35,304,398 that recommend their game are the interactions. Game details come from FronkonGames'
Steam Games Dataset (version 66, MIT), and player quotes from the 2018 UCSD reviews (ADR-0021). A
5-core leaves 18,033,639 interactions, 1,623,359 users and 31,896 games. Global time split: train
before 2022-01-04 (14,421,875 interactions), validation to 2022-07-09, test after. Test users need
train history and test games must be known, which drops 224,358 test rows without history and
508,363 on unseen games, leaving 658,150 rows from 311,126 users. Usernames are hashed; no other
personal data is used. Cold-start users (at most four train games) are scored separately.

## Metrics (sealed test set, 20,000 users, 95% bootstrap intervals)

| Model | NDCG@10 | Recall@20 | MRR | ILD@10 | Coverage@10 |
| --- | --- | --- | --- | --- | --- |
| **Whyfinder** (blend + DPP) | 0.0628 [0.0605, 0.0652] | 0.1714 [0.1664, 0.1761] | 0.0707 | 0.862 | 0.365 |
| Blend, no re-ranking | 0.0642 [0.0618, 0.0666] | 0.1716 [0.1666, 0.1761] | 0.0712 | 0.811 | 0.377 |
| EASE^R | 0.0647 [0.0622, 0.0671] | 0.1749 [0.1700, 0.1795] | 0.0719 | 0.819 | 0.290 |
| iALS | 0.0474 | 0.1288 | 0.0545 | 0.805 | 0.135 |
| Item-kNN | 0.0467 | 0.1252 | 0.0536 | 0.784 | 0.376 |
| PPR | 0.0265 | 0.0722 | 0.0311 | 0.730 | 0.666 |
| Popularity | 0.0211 [0.0198, 0.0224] | 0.0636 [0.0608, 0.0666] | 0.0244 | 0.781 | 0.004 |

Against the targets fixed in ADR-0006 before the test set was read, all are met:

- The blend is non-inferior to iALS on NDCG@10 (+0.0168, 95% CI +0.0147 to +0.0188).
- Whyfinder beats popularity on NDCG@10 (+0.0417, p < 0.001) and on Recall@20 (+0.1078,
  p < 0.001). This is the target v1.1.0 missed on the 2018 data, where popularity was as good at
  the top of the list.
- The DPP closes 26.9% of the ILD headroom (0.811 → 0.862) at an NDCG@10 cost of 0.0014.

EASE^R alone is level with the blend on accuracy (inside each other's intervals). What the graph
and the DPP add is variety and reach: Whyfinder's top 10 covers 36.5% of the catalogue across users,
against EASE^R's 29%, with more varied lists.

The 20,000 cold-start test users, with one to four train games, show the same order: Whyfinder
0.0673 NDCG@10, EASE^R 0.0707, popularity 0.0256 (`eval-cold-test.json`).

## Explanation quality (sealed test set)

Additivity 100% (contributions sum to the score within 1e-9); counterfactual validity 100% (every
removal set, re-run through the full pipeline, drops the pick); deletion test 98.0% of users
(removing the three most-attributed games pushes the pick further down than removing three
random ones). On 1,000 test users the greedy counterfactual is on average 0.006 games larger than
the exact minimum, and a shuffled-model check correlates at −0.017, so the attributions track this
model and not a generic popularity signal (`eval-test.json`).

## Retrieval and generated words

These were measured on the frozen v1.1.0 demo slice (`data/eval/`) and are unchanged by the new
catalogue. Review retrieval (BM25, LSA vectors in a hand-written HNSW, RRF) runs over 6,000 review
quotes from the train period. HNSW recall@10 against exact search is 0.999 at efSearch 64 on those
vectors, and 0.963 on 99,693 sentences from the full corpus (`docs/evidence/hnsw-bench.md`). By
default explanations are template sentences built from the exact attributions plus verbatim
quotes, every one checked. A local model can write them instead (ADR-0009), with each sentence
pinned to its fact during decoding. A judge model reads the result: the default, llama3.1:8b, is
entailed as often as the template when it speaks, but contradicts the facts in 10% of its sentences
against the template's 4%, and 30% of its answers run long and fall back. So model-written
sentences stay opt-in. The ask box (ADR-0023) answers with templates built from what it retrieved.

## Limitations

- An interaction is a review that recommends the game: players who write reviews are a minority,
  and hours played are a noisy signal.
- The play data ends in 2022. Newer games reach players only through their tags and studios, and
  player quotes come from the 2018 reviews, so games released since have none.
- Co-play edges and popularity favour games many people already play; the item cap keeps the long
  tail out of EASE (PPR still reaches it).
- The settings were tuned on the 2018 data and not tuned again for this catalogue.
- Retrieval quality is not yet measured against human grades (#33).

## Ethics

No personal data beyond hashed usernames. Quotes are at most 25 words, attributed to no one. The
datasets are cited: Kaggle's Game Recommendations on Steam (antonkozyriev, CC0), FronkonGames'
Steam Games Dataset (MIT), and the UCSD reviews (Kang and McAuley, ICDM 2018; Wan and McAuley,
RecSys 2018; Pathak, Gupta and McAuley, SIGIR 2017).

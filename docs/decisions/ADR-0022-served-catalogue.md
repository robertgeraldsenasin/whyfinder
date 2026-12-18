# ADR-0022: The served catalogue: a model built offline, rows fetched on demand

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** Robert Gerald Senasin

## Context

The demo builds EASE^R in the browser (ADR-0015): one Cholesky factorisation of an n × n matrix,
O(n³). On one core that takes 0.08 s at 500 games, 0.8 s at 1,000, 3.1 s at 1,500 and 14.3 s at
2,000 (#98). The slice cannot grow much past 1,000, and with the Kaggle catalogue (ADR-0021) there
are 31,896 games in the k-core and 166,785 with metadata. In a pitch, 1,000 games felt small, and no
game released after the play data could ever be recommended (#112).

What the browser does with a model is cheap. Scoring a history is Σ_j x_j·M_j, a sum over the rows of
the games you love; re-ranking, attributions and counterfactuals read nothing else. Only building M
is expensive.

## Options considered

1. **Keep building live, cap the catalogue at about 1,500 games.** Honest about the browser, but too
   small, and nothing new can appear.
2. **A latent-factor model (iALS) shipped as vectors.** Small and fast, but its scores are dot
   products of latent factors: the exact per-game attributions (FR-10) would be gone.
3. **Build M offline and ship it as sparse rows; the browser fetches the rows it needs** (chosen).
   The model, the attributions and the counterfactuals stay exactly the blend; only the build moves.

## Decision

Option 3.

- **Games.** The `catalogue.played` (12,000) games with the most train players, plus games released
  on or after the train cut-off that nobody in the play data played but that Steam players reviewed
  at least `catalogue.new_min_reviews` (2,000) times: 1,138 of them, the most reviewed first, up to
  `catalogue.new_max`. 13,138 games in all.
- **Model.** The same blend as everywhere. EASE^R is built on the recency-weighted Gram of the played
  games (ADR-0020). The graph covers every game: co-play edges among the played games, and tag,
  developer and publisher edges for all of them. Π comes from forward push over that graph. Then
  M = β·B/c_B + (1−β)·Π/c_Π, and each row is cut to its `catalogue.row_k` (100) largest entries, as
  the served model always was (ADR-0015). A newer game has no EASE^R row or column. It reaches you,
  and you reach from it, through its tags and studios only.
- **Exactness.** B, Π and the co-play cosines are rounded to float32 *before* blending, cutting and
  building the graph, and those float32 values are what is shipped. The Python export, the API and
  the browser all rebuild each row as β·(b/c_B) + (1−β)·(π/c_Π) from the same numbers. Scores,
  picks, attributions, counterfactuals and paths therefore agree exactly (a golden test runs the
  browser engine on a fixture the Python build writes), and sum(contributions) == score still holds.
- **Files.** `catalogue.json` holds the games (columnar), the constants and the parameters.
  `graph.bin` holds the co-play neighbours and rebuilds the exact graph. `docs.json` holds short
  descriptions for the ask box (ADR-0023). `rows/NNN.bin` holds 128 rows each. All of it comes to
  22 MB, published with the CI release and fetched by the site and API builds; it is never
  committed. The browser loads the games and the graph at start (about 4 MB) and one 150 KB shard
  per game in your sky.
- **Sky.** The slice's games keep their positions; every other game is placed at the weighted mean
  of its most similar already-placed games. Stars are drawn by level of detail (about 2,500 at full
  view, more as you zoom), and only drawn stars can be tapped.
- **Under the hood** still builds EASE^R and the graph live, on the 1,000-game slice. It replays that
  build, while the picks and their reasons come from the catalogue.

## Consequences

- On the CI runner the build takes about 2.5 minutes: Gram 21 s, EASE^R on 12,000 games 26 s, Π for
  13,138 seeds 72 s, the rows 15 s.
- Changing β in the browser reweighs the shipped entries of each row, which were chosen at the
  tuned β. That is exact for the tuned β and an approximation for any other.
- Games newer than the play data cannot be validated: nobody in the held-out data played them. They
  are flagged in the interface, and their sentence says how they were reached.
- The served model is scored on validation in the same build (`eval.json`): by score, before
  re-ranking, against popularity and trending popularity on the same users. On the first build
  (`results/validation/served-catalogue-2026-12-18.json`, 20,000 validation users, 2,000 bootstrap
  resamples):

  | | NDCG@10 | Recall@20 | Coverage@10 |
  | --- | --- | --- | --- |
  | Served catalogue | 0.0699 | 0.1758 | 0.220 |
  | Trending (last 30 days of train) | 0.0269 | 0.0868 | 0.001 |
  | Popularity | 0.0200 | 0.0536 | 0.002 |

  The served model beats trending popularity by 0.043 NDCG@10 (95% interval 0.040 to 0.046) and
  popularity by 0.050 (0.047 to 0.052). On the 2018 data the 1,000-game slice lost to trending
  popularity (0.0578 against 0.0695, #97). The sealed test set is still read only by `release.yml`.

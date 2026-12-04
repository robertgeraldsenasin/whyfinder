# ADR-0020: Recency-weighted co-occurrence for EASE^R and the co-play edges

- **Status:** Accepted
- **Date:** 2026-12-04
- **Deciders:** Robert Gerald Senasin

## Context

One ADR-0006 target is still missed: Whyfinder beating popularity on NDCG@10 (v1.1.0 test: 0.0447
against 0.0454, p = 0.78). No setting in the tuning grid closes it (#97).

The split is by time (ADR-0002). Train ends on 2017-05-31; validation covers June to September
2017 and test starts on 2017-10-01. What people play next looks much more like what was played
lately than like the whole history. On the CI subsample's validation users (3,054 users, 2,000
games, the gate's sample), popularity scores 0.0450 NDCG@10 when every train interaction counts
the same, and 0.0695 when an interaction's weight halves every 30 days. Every Whyfinder model
learned from co-occurrence counted the same way whether the pair was played in 2011 or in May 2017.

Two constraints shape the fix. Scores must stay exact sums over the user's games (FR-10). And
release trains on data up to T1 but tests from T2, four months later, so anything tuned on
validation, which starts right at T1, will look better there than it can on test.

## Options considered

1. **Scale each candidate game by its recent popularity**, M' = M·diag(w) with w a trend score.
   Still additive. On validation it lifts the blend to 0.058-0.068 NDCG@10, but coverage@10 falls
   from 0.50 to 0.07-0.29 and the lists get more popular (ARP@10 0.26 to 0.32-0.38): it is
   popularity entering through the back door, and it adds a factor the explanation would have to
   show.
2. **Weight the user's history by how recently they played each game.** The demo and the API take
   a list of liked games with no dates, so the served model could not do this.
3. **Weight each training interaction by its age before building the Gram matrix** that EASE^R
   and the co-play edges learn from. Scoring is unchanged.
4. Leave the model alone and keep reporting the miss.

## Decision

Option 3. Each training interaction gets the weight

    w_ui = 0.5^(age_ui / h),   rescaled so the mean weight is 1,

with the age in days counted back from the newest train interaction (the data's own clock, never
the wall clock), and

    G_ij = Σ_u √(w_ui · w_uj).

A pair counts in full when both plays are recent and fades as either ages. The rescaling keeps
tr G equal to the number of interactions, as in the plain Gram, so λ = 500 keeps its meaning.
EASE^R and the graph's co-play cosine are built from this G; item-kNN stays the plain-count
baseline of §A1, and popularity is untouched. `h = 180` days (`recency.half_life_days` in
params.yaml; `null` turns it off). The tuner searches `[null, 90, 180, 365]` first, so a full-data
`tune.yml` run can confirm or move it.

Scoring is still s_u = x_u M, so attributions stay exact and the counterfactual search, the DPP and
the browser engine's arithmetic are unchanged.

**What was measured.** Validation users of the CI subsample only; the test split stays sealed.

Gate sample (train to T1), against main:

| | NDCG@10 | Recall@20 | ILD@10 | Coverage@10 | ARP@10 |
| --- | --- | --- | --- | --- | --- |
| Popularity | 0.0450 | 0.0995 | 0.768 | 0.026 | 0.436 |
| Whyfinder, main | 0.0470 | 0.1313 | 0.847 | 0.478 | 0.262 |
| Whyfinder, recency h = 180 | **0.0608** | **0.1465** | 0.849 | 0.548 | 0.229 |
| Blend by score, main / recency | 0.0496 / 0.0627 | 0.1311 / 0.1464 | 0.803 / 0.801 | 0.504 / 0.565 | 0.258 / 0.225 |

The gate, run as a gainer: NDCG@10 +0.0138 (95% CI +0.0099 to +0.0178), Recall@20 +0.0152
(+0.0074 to +0.0228), ILD@10 +0.0022, all superior. Explanation checks on 1,000 users: additivity
and counterfactual validity 1.0, deletion 0.969 (main 0.958), minimality gap 0.014 (main 0.013).
The DPP still closes 24% of the ILD headroom at an NDCG cost of 0.0019, inside ADR-0006's rule.

Against popularity, by the same paired bootstrap, with and without test's four-month gap (train cut
four months before T1, scored on the same validation interactions):

| Whyfinder (blend + DPP) | Train to T1 (3,054 users) | Train to T1 − 4 months (2,826 users) |
| --- | --- | --- |
| Popularity | 0.0450 | 0.0481 |
| Recency off (main) | 0.0470; Δ +0.0020 (−0.0031, +0.0069), p = 0.23 | 0.0445; Δ −0.0036 (−0.0085, +0.0014), p = 0.92 |
| h = 90 | 0.0563; Δ +0.0114 (+0.0054, +0.0174), p < 0.001 | 0.0530; Δ +0.0049 (−0.0009, +0.0109), p = 0.048 |
| **h = 180** | **0.0608; Δ +0.0158 (+0.0102, +0.0213), p < 0.001** | **0.0556; Δ +0.0074 (+0.0020, +0.0129), p = 0.003** |
| h = 365 | 0.0573; Δ +0.0124 (+0.0070, +0.0173), p < 0.001 | 0.0519; Δ +0.0038 (−0.0013, +0.0087), p = 0.075 |

With the gap, main loses to popularity (p = 0.92), much as it did on test (p = 0.78), which is the
reason to trust this check more than the first column. 180 days is the best of the three there,
and the only one whose interval clears zero. Recall@20 beats popularity with p ≤ 0.005 in every
row. λ and β were not re-tuned: on a small grid (λ 250 to 1,000, β 0.25 and 0.5, with the decay on
EASE^R only) the blend moved by at most 0.0035 either way, less than the intervals above, so they
stay where ADR-0006 put them until a full-data `tune.yml` run says otherwise.

The lists also get less popular (ARP@10 down) and cover more of the catalogue, because the gain
comes from co-play that is current, not from favouring hits.

**What it does not show.** Popularity with a 30-day half-life, which is not one of the ADR-0006
baselines, still scores above every Whyfinder setting on this sample (0.0695 without the gap and
0.0614 with it, against 0.0608 and 0.0556). The target was set against all-time popularity and this
record does not move it, but the model card should name the stronger baseline. The numbers above
come from the 5% CI subsample; full-data validation (`tune.yml`) and the next release are what
count.

**Full-data validation** (`tune.yml` run 47295552183, 5,000 users, 8,000 games,
`results/validation/tune-2026-12-04.json`; no gap between train and the scored interactions).
EASE^R alone at λ = 500 scores 0.0436 NDCG@10 with recency off, 0.0583 at h = 90, 0.0560 at
h = 180 and 0.0507 at h = 365, so the gain holds on the full data and is larger there than on the
subsample. The tuner then picks λ = 2,000 and β = 0.25, giving the blend 0.0601 and Whyfinder (θ = 1)
0.0578, against 0.0441 and 0.0413 in the November tune without recency.

It prefers h = 90 because it tunes with no gap, and a shorter memory always wins when the scored
plays start the day after train ends. With test's four-month gap on the subsample, 90 days was the
weaker setting (its interval crossed zero) and 180 the stronger, so params keep h = 180 and λ = 500
for now. Choosing h and λ together under a simulated gap, on the full data, is the next step before
the release (#98 is the other).

## Consequences

- The gate scores the new model on every PR; main's results stay the reference until the next
  release re-scores test.
- The demo and the API compute EASE^R and the graph themselves from the Gram matrix in
  `demo-slice.json` (ADR-0015, ADR-0019), which is still the plain count. Until #98 ships the
  weighted matrix there, the served model is v1.1.0's, so **the next release is blocked on #98**:
  the release must not claim numbers for a model the demo does not run.
- Features now carry each interaction's age (`Features.ages`, aligned with X), and a train frame
  must not repeat a (user, game) pair, which the data contract already forbids.
- Training costs one more sparse product (O(nnz)); nothing changes at serving time.

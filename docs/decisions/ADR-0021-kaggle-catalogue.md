# ADR-0021: The Kaggle catalogue: 41M recommendations to 2022, metadata to 2026

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** Robert Gerald Senasin

## Context

Everything so far learns from the UCSD Steam reviews (ADR-0003): 7.8M reviews from 2010 to January
2018, 15,474 games. The demo serves the 1,000 most-played (ADR-0015). Tried on a phone and in a
pitch, that catalogue is small and old: no game from the last eight years can be recommended, and
1,000 games covers 60% of what validation users went on to play (#98, #111).

Two public datasets fix both problems:

- **Game Recommendations on Steam** (Kaggle, antonkozyriev, version 28, CC0). 41,154,794
  recommendations from 14.3M users on 50,872 games, from 2010 to the end of 2022, each with the hours
  played, the date and whether the user recommends the game. 35,304,398 of them are
  recommendations. The dataset also carries a short description and tags per game. It has no
  review text.
- **Steam Games Dataset** (FronkonGames, MIT): version 65 (updated 2026-12-13) when this was decided, version 66 (2026-12-20) since #130. 155,369 games in version 65,
  including 2026 releases: name, release date, price, short description, header image, developers,
  publishers, genres, Steam's categories (single-player, co-op ...), tags with player votes, and
  Steam's positive and negative review counts.

## Options considered

1. **Keep UCSD and add newer metadata only.** No credentials needed. Newer games would join the
   catalogue but not the play data, so the collaborative model, the part that makes the picks good,
   would stay in 2018.
2. **Kaggle recommendations + FronkonGames metadata** (chosen). Five times the interactions, five
   years newer. Needs a Kaggle API token in CI (`KAGGLE_API_TOKEN`).
3. **Steam Reviews 2024** (Kaggle, 128M reviews to 2024, with text). Newest, but tens of gigabytes
   to fetch and parse on every data run, and its licence is unclear.

## Decision

Option 2, selected by `data.source: kaggle` (`ucsd` still reproduces v1).

- **Interactions.** A recommendation is an interaction, as a UCSD review was. A review that does
  not recommend the game is dropped (5,850,396 of them): a game someone played and disliked is not
  a taste to build on. Hours give the confidence as before. The rows are mapped onto the interim
  review columns, so cleaning, the k-core, the time split, the features and the evaluation run
  unchanged.
- **Catalogue.** FronkonGames' metadata wins where both datasets have a value. Kaggle's
  `games.csv` and descriptions fill in the rest. Tags are ordered by player votes. Every game with a
  title is in the catalogue, including those released after the play data ends. Those can be
  reached only through the graph's tag, developer and publisher edges.
- **Quotes.** The Kaggle data has no text, so the UCSD reviews stay as the source of player quotes
  (`data/interim/ucsd_reviews.parquet`). Steam app IDs are shared, so a quote attaches to the same
  game. Quotes only come from reviews before 2018, all before the new train cut-off.
- **Fetching.** Kaggle serves zip archives. Each dataset version is pinned in its URL. The members
  we use are extracted and verified one by one by SHA-256, and the archive is deleted. The token is
  sent only to Kaggle: it never follows the redirect to the storage host.
- **Scale.** Cleaning factorises usernames and dates before hashing and parsing them, and orders
  rows with one `lexsort` over numbers instead of a multi-column sort over strings. A test checks
  it against the plain pandas version.
- **CI data.** The CI subsample moves to the release `data-ci-v2` and takes 2% of users (there are
  far more of them).

## The first data run

On the CI runner, fetching took 45 s and the pipeline 12.5 minutes, from download to the slice and
the quotes. Its numbers (`data/stats.json`):

| | v1 (UCSD) | v2 (Kaggle) |
| --- | --- | --- |
| Interactions after cleaning | 6,889,728 | 35,304,383 |
| Users after cleaning | 2,567,538 | 12,663,134 |
| Games played | 15,474 | 37,419 |
| Catalogue (games with metadata) | 32,132 | 166,785 |
| k-core (k = 5): interactions, users, games | 3,484,694; 281,210; 11,961 | 18,033,639; 1,623,359; 31,896 |
| Train cut-off T1, test start T2 | 2017-05-31, 2017-10-01 | 2022-01-04, 2022-07-09 |
| Train interactions | 2,787,177 | 14,421,875 |

The whole run peaked at 15.2 GB of the runner's 16 GB. Every stage now reports its own peak
(`WHYFINDER_PEAK=1`). After three changes (the 1 GB metadata file decoded one record at a time,
the hashed user strings shared instead of copied, and usernames and dates dictionary-encoded in
Arrow), cleaning is the heaviest stage at 13.8 GB, then parsing at 10.4 GB and the k-core at 9.4 GB.
That leaves about 2 GB of headroom: a larger dataset needs cleaning done in chunks.

## Consequences

- Every number in `results/` and the README describes v1's data until the models are evaluated
  again on this catalogue. The sealed v1 test numbers stand as they were.
- A data run downloads about 1.1 GB from Kaggle and 1.3 GB from UCSD, and needs `KAGGLE_API_TOKEN`
  (or `KAGGLE_USERNAME` and `KAGGLE_KEY`) as repository secrets.
- New FronkonGames versions are not picked up by themselves: bumping the pinned version is a
  reviewed change, with new checksums.
- Older FronkonGames versions do not stay downloadable. Version 65 answered 404 on 2026-12-20, a
  week after it was published, and so a pin can expire under a data run or a release (#130). A
  pinned version that answers 404 now fails with `VersionGoneError`, naming the current version and
  the versions Kaggle lists. The pin then moves to the newest version, which is the one most likely
  to stay downloadable and the closest to the catalogue already served. Its new checksums are
  recorded by a data run, and the served catalogue is rebuilt from it.
- Attribution: CITATION.cff and the README credit both datasets. FronkonGames' descriptions come
  from the Steam store, so only short, trimmed descriptions are kept and shown.

"""The raw files Whyfinder downloads (docs/spec/03_DATA.md, ADR-0021).

Two catalogues. The UCSD McAuley Lab Steam files (2010-2018) publish no licence and ask users to
cite the papers in CITATION.cff; their review text stays the source of player quotes. The default
catalogue since ADR-0021 is Kaggle's "Game Recommendations on Steam" (41M recommendations to the end
of 2022, CC0) with FronkonGames' Steam Games Dataset (155k games to December 2026, MIT) for
metadata. Kaggle files come as versioned zip archives: each version is pinned, the members we use
are extracted and each is verified by SHA-256. Nothing raw is ever committed.
"""

from __future__ import annotations

from dataclasses import dataclass

BASE_URL = "https://mcauleylab.ucsd.edu/public_datasets/data/steam"
KAGGLE_URL = "https://www.kaggle.com/api/v1/datasets/download"


@dataclass(frozen=True)
class Source:
    """One raw file: where it comes from and what it is used for.

    An archive source lists the `members` to keep; they are extracted to `<raw>/<name>/<member>`
    and verified one by one (the archive itself is deleted). `auth` names the credentials the
    download needs ("kaggle": the KAGGLE_API_TOKEN, or KAGGLE_USERNAME and KAGGLE_KEY).
    """

    name: str
    filename: str
    url: str
    purpose: str
    members: tuple[str, ...] = ()
    auth: str | None = None
    licence: str = "none published; cite the papers"

    def paths(self) -> tuple[str, ...]:
        """The files this source leaves in the raw directory, relative to it."""
        if not self.members:
            return (self.filename,)
        return tuple(f"{self.name}/{member}" for member in self.members)


SOURCES: dict[str, Source] = {
    source.name: source
    for source in (
        Source(
            "reviews",
            "steam_reviews.json.gz",
            f"{BASE_URL}/steam_reviews.json.gz",
            "Version 2 reviews: interactions (review = positive, hours = confidence), RAG corpus",
        ),
        Source(
            "games",
            "steam_games.json.gz",
            f"{BASE_URL}/steam_games.json.gz",
            "Version 2 game metadata: titles, tags, genres, developers, publishers, prices, dates",
        ),
        Source(
            "au_items",
            "australian_users_items.json.gz",
            f"{BASE_URL}/australian_users_items.json.gz",
            "Version 1 owned games with playtime: robustness dataset",
        ),
        Source(
            "au_reviews",
            "australian_user_reviews.json.gz",
            f"{BASE_URL}/australian_user_reviews.json.gz",
            "Version 1 recommend labels: explanation sanity check",
        ),
        Source(
            "bundles",
            "bundle_data.json.gz",
            f"{BASE_URL}/bundle_data.json.gz",
            "Bundle co-membership: optional graph edges",
        ),
        Source(
            "recommendations",
            "game-recommendations-on-steam-v28.zip",
            f"{KAGGLE_URL}/antonkozyriev/game-recommendations-on-steam?datasetVersionNumber=28",
            "41M recommendations 2010-2022 (user, game, hours, date, recommended): interactions",
            members=("recommendations.csv", "games.csv", "games_metadata.json"),
            auth="kaggle",
            licence="CC0-1.0",
        ),
        Source(
            "catalogue",
            "steam-games-dataset-v65.zip",
            f"{KAGGLE_URL}/fronkongames/steam-games-dataset?datasetVersionNumber=65",
            "155k games to December 2026: titles, descriptions, tags with votes, studios, dates",
            members=("games.json",),
            auth="kaggle",
            licence="MIT",
        ),
    )
}

#: The files each catalogue's pipeline needs; the others are fetched on demand (`--only`).
#: The Kaggle pipeline still reads the UCSD reviews, for their text: the player quotes.
REQUIRED: dict[str, tuple[str, ...]] = {
    "ucsd": ("reviews", "games"),
    "kaggle": ("recommendations", "catalogue", "reviews"),
}

"""Parsers for the Kaggle catalogue (ADR-0021, FR-02): recommendations and game metadata.

Interactions come from "Game Recommendations on Steam" (`recommendations.csv`: one review per user
and game with the hours played, the date and whether the user recommends it). Only recommended
games become interactions, as a UCSD review did: a game someone played and does not recommend is
not a taste to build on. The rows are mapped onto the interim review columns of `parse.py`, so
cleaning, the k-core, the split and everything after run unchanged.

The catalogue joins that dataset's `games.csv` and `games_metadata.json` with FronkonGames' Steam
Games Dataset (`games.json`, a dict keyed by app ID), which is newer and richer: tags ordered by
player votes, studios, genres and Steam's categories (single-player, co-op ...). FronkonGames wins
where both have a value.

Every reader streams or reads one file once; malformed rows are counted, and more than `tolerance`
of them is an error, as for the UCSD files.
"""

from __future__ import annotations

import csv
import html
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from whyfinder.data.parse import (
    DEFAULT_TOLERANCE,
    GAME_SCHEMA,
    REVIEW_SCHEMA,
    ParseStats,
    _check,
    _float,
    _int,
    _price,
    _text,
)

#: The catalogue columns: the UCSD ones plus a short description, the header image and Steam's
#: review counts (positive, negative), which the newer games need in place of play data.
CATALOGUE_SCHEMA = pa.schema(
    [
        *GAME_SCHEMA,
        ("description", pa.string()),
        ("image", pa.string()),
        ("positive", pa.int64()),
        ("negative", pa.int64()),
    ]
)
DESCRIPTION_CHARS = 400
_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")

RECOMMENDATION_TYPES = {
    "app_id": pa.int64(),
    "funny": pa.int64(),
    "date": pa.string(),
    "is_recommended": pa.bool_(),
    "hours": pa.float64(),
    "user_id": pa.int64(),
    "review_id": pa.int64(),
}


@dataclass(frozen=True)
class RecommendationStats(ParseStats):
    """Counts from parsing the recommendations, with how many were not recommendations."""

    not_recommended: int = 0


def parse_recommendations(
    raw: Path, out_reviews: Path, *, tolerance: float = DEFAULT_TOLERANCE
) -> RecommendationStats:
    """Stream `recommendations.csv` into the interim review columns, recommended rows only.

    `username` is the dataset's user ID as text (already anonymous; cleaning salts and hashes it
    like any username), `found_funny` its `funny` count; the UCSD-only columns are null.
    """
    malformed = 0

    def skip(_row: object) -> str:
        nonlocal malformed
        malformed += 1
        return "skip"

    reader = pacsv.open_csv(
        raw,
        read_options=pacsv.ReadOptions(block_size=64 << 20),
        parse_options=pacsv.ParseOptions(invalid_row_handler=skip),
        convert_options=pacsv.ConvertOptions(
            column_types=RECOMMENDATION_TYPES,
            include_columns=list(RECOMMENDATION_TYPES),
            true_values=["true", "True"],
            false_values=["false", "False"],
            strings_can_be_null=True,
        ),
    )
    out_reviews.parent.mkdir(parents=True, exist_ok=True)
    rows = written = rejected = 0
    with pq.ParquetWriter(out_reviews, REVIEW_SCHEMA, compression="zstd") as writer:
        for batch in reader:
            rows += batch.num_rows
            keep = pc.fill_null(batch.column("is_recommended"), False)
            kept = batch.filter(keep)
            n = kept.num_rows
            rejected += batch.num_rows - n
            table = pa.table(
                {
                    "review_id": kept.column("review_id"),
                    "username": pc.cast(kept.column("user_id"), pa.string()),
                    "steam_user_id": pa.nulls(n, pa.string()),
                    "game": kept.column("app_id"),
                    "hours": kept.column("hours"),
                    "date": kept.column("date"),
                    "early_access": pa.nulls(n, pa.bool_()),
                    "found_funny": kept.column("funny"),
                },
                schema=REVIEW_SCHEMA,
            )
            writer.write_table(table)
            written += n
    lines = rows + malformed
    _check(raw, lines, malformed, tolerance)
    return RecommendationStats(lines, malformed, written, not_recommended=rejected)


def plain(text: object, limit: int = DESCRIPTION_CHARS) -> str | None:
    """Store text → one line of plain text: tags dropped, entities decoded, cut at a word
    boundary near `limit` characters with an ellipsis."""
    value = _text(text)
    if value is None:
        return None
    value = _SPACE.sub(" ", html.unescape(_TAG.sub(" ", value))).strip()
    if not value:
        return None
    if len(value) <= limit:
        return value
    cut = value[:limit].rsplit(" ", 1)[0].rstrip(" ,;:")
    return cut + "…"


def _names(value: object) -> list[str]:
    if isinstance(value, dict):
        # Tags with their vote counts: most votes first, ties by name.
        pairs = [(str(k).strip(), _float(v) or 0.0) for k, v in value.items() if str(k).strip()]
        return [k for k, _ in sorted(pairs, key=lambda kv: (-kv[1], kv[0]))]
    if isinstance(value, list | tuple):
        return [s for s in (_text(v) for v in value) if s]
    return []


def _joined(value: object) -> str | None:
    names = _names(value)
    return ", ".join(names) if names else _text(value) if isinstance(value, str) else None


def iter_json_lines(path: Path) -> Iterator[dict[str, Any] | None]:
    """One JSON object per line; None for a line that is not one."""
    with path.open("rb") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            try:
                value = json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError):
                yield None
                continue
            yield value if isinstance(value, dict) else None


_WS = re.compile(r"\s*")
#: The FronkonGames fields the catalogue reads; the rest of each record (long descriptions,
#: screenshots, movies, languages) is dropped as soon as the record is decoded.
FRONKON_FIELDS = (
    "name",
    "release_date",
    "price",
    "short_description",
    "header_image",
    "developers",
    "publishers",
    "genres",
    "categories",
    "tags",
    "positive",
    "negative",
    "metacritic_score",
)


def iter_object_items(path: Path) -> Iterator[tuple[str, Any]]:
    """The (key, value) pairs of a JSON file holding one large object, decoding one value at a time,
    so a 1 GB file never becomes 1 GB of Python objects at once."""
    text = path.read_text(encoding="utf-8")
    decoder = json.JSONDecoder()

    def skip(i: int) -> int:
        match = _WS.match(text, i)
        return match.end() if match else i

    i = skip(0)
    if text[i : i + 1] != "{":
        raise ValueError(f"{path.name}: expected an object keyed by app ID")
    i = skip(i + 1)
    if text[i : i + 1] == "}":
        return
    while True:
        key, i = decoder.raw_decode(text, i)
        i = skip(i)
        if text[i : i + 1] != ":":
            raise ValueError(f"{path.name}: expected ':' at character {i}")
        value, i = decoder.raw_decode(text, skip(i + 1))
        yield str(key), value
        i = skip(i)
        if text[i : i + 1] == ",":
            i = skip(i + 1)
        elif text[i : i + 1] == "}":
            return
        else:
            raise ValueError(f"{path.name}: expected ',' or '}}' at character {i}")


def catalogue_row(
    app: int, kaggle: dict[str, Any], meta: dict[str, Any], fg: dict[str, Any]
) -> dict[str, Any]:
    """One game's catalogue columns from the three sources (FronkonGames first)."""
    genres = _names(fg.get("genres"))
    tags = _names(fg.get("tags")) or _names(meta.get("tags"))
    title = _text(fg.get("name")) or _text(kaggle.get("title"))
    price = _price(fg.get("price")) if "price" in fg else _price(kaggle.get("price_final"))
    metascore = _float(fg.get("metacritic_score"))
    return {
        "game": app,
        "title": title,
        "developer": _joined(fg.get("developers")),
        "publisher": _joined(fg.get("publishers")),
        "genres": genres,
        "tags": tags,
        "specs": _names(fg.get("categories")),
        "price": price,
        "release_date": _text(fg.get("release_date")) or _text(kaggle.get("date_release")),
        "early_access": ("Early Access" in genres) if genres else None,
        "sentiment": _text(kaggle.get("rating")),
        "metascore": metascore if metascore else None,
        "description": plain(fg.get("short_description")) or plain(meta.get("description")),
        "image": _text(fg.get("header_image")),
        "positive": _int(fg.get("positive")),
        "negative": _int(fg.get("negative")),
    }


def parse_catalogue(
    kaggle_games: Path,
    kaggle_meta: Path,
    fronkon: Path,
    out_games: Path,
    *,
    tolerance: float = DEFAULT_TOLERANCE,
) -> ParseStats:
    """Join the three metadata files into the interim catalogue, one row per app ID, sorted.

    `lines` counts the records read across the three files and `malformed` the ones that could not
    be read; a game is written when any source has it with a usable ID.
    """
    lines = malformed = 0
    kaggle: dict[int, dict[str, Any]] = {}
    with kaggle_games.open(newline="", encoding="utf-8") as f:
        for record in csv.DictReader(f):
            lines += 1
            app = _int(record.get("app_id"))
            if app is None:
                malformed += 1
                continue
            kaggle.setdefault(app, dict(record))
    meta: dict[int, dict[str, Any]] = {}
    for entry in iter_json_lines(kaggle_meta):
        lines += 1
        app = _int(entry.get("app_id")) if entry is not None else None
        if entry is None or app is None:
            malformed += 1
            continue
        meta.setdefault(app, entry)
    fg: dict[int, dict[str, Any]] = {}
    for key, record in iter_object_items(fronkon):
        lines += 1
        app = _int(key)
        if app is None or not isinstance(record, dict):
            malformed += 1
            continue
        fg.setdefault(app, {k: record[k] for k in FRONKON_FIELDS if k in record})
    _check(fronkon, lines, malformed, tolerance)

    out_games.parent.mkdir(parents=True, exist_ok=True)
    apps = sorted(set(kaggle) | set(fg))
    rows = [
        catalogue_row(app, kaggle.get(app, {}), meta.get(app, {}), fg.get(app, {})) for app in apps
    ]
    rows = [r for r in rows if r["title"]]
    pq.write_table(
        pa.Table.from_pylist(rows, schema=CATALOGUE_SCHEMA), out_games, compression="zstd"
    )
    return ParseStats(lines, malformed, len(rows))

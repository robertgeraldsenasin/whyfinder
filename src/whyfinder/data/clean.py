"""Clean parsed reviews into interactions and parsed metadata into the catalogue (FR-02).

Rules (docs/spec/03_DATA.md): drop rows without a user or a game; keep only games with metadata;
pseudonymise usernames with a salted SHA-256; dedupe (user, game) keeping the most hours; clip hours
at the 99.9th percentile. Dates that don't parse become NaT and are counted.
"""

from __future__ import annotations

import hashlib
import html
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd

DATE_FORMATS = ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%d %B, %Y", "%d %b, %Y")


@dataclass(frozen=True)
class CleanStats:
    """Counts and coverage from cleaning; written into data/stats.json."""

    rows_in: int
    dropped_no_user: int
    dropped_no_game: int
    dropped_unknown_game: int
    duplicates_removed: int
    rows_out: int
    users: int
    games: int
    date_coverage: float
    hours_coverage: float
    hours_clip: float
    date_min: str | None
    date_max: str | None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def parse_dates(raw: pd.Series) -> pd.Series:
    """Parse date strings in any of the known formats; unparseable values become NaT."""
    out = pd.Series(pd.NaT, index=raw.index, dtype="datetime64[ns]")
    remaining = raw.notna()
    for fmt in DATE_FORMATS:
        if not remaining.any():
            break
        parsed = pd.to_datetime(raw[remaining], format=fmt, errors="coerce")
        hit = parsed.notna()
        out.loc[parsed.index[hit]] = parsed[hit].astype("datetime64[ns]")
        remaining.loc[parsed.index[hit]] = False
    return out


def hash_user(username: str, salt: str) -> str:
    """Salted SHA-256 of a username, 16 hex characters (64 bits; collisions negligible here)."""
    return hashlib.sha256(f"{salt}\x00{username}".encode()).hexdigest()[:16]


def _factorize(column: pd.Series, rows: np.ndarray) -> tuple[np.ndarray, list[Any]]:
    """Codes and distinct values of `column` at `rows` (code −1 for a missing value). An
    Arrow-backed column is dictionary-encoded in Arrow, so tens of millions of strings never
    become Python objects; only the distinct values do."""
    if hasattr(column.array, "__arrow_array__"):
        import pyarrow as pa
        import pyarrow.compute as pc

        values = column.array.__arrow_array__()
        if not isinstance(values, pa.ChunkedArray):
            values = pa.chunked_array([values])
        encoded = pc.dictionary_encode(values.take(pa.array(rows))).combine_chunks()
        codes = pc.fill_null(encoded.indices, -1).to_numpy(zero_copy_only=False)
        return np.asarray(codes, dtype=np.int64), encoded.dictionary.to_pylist()
    codes, values = pd.factorize(column.iloc[rows], sort=False)
    return np.asarray(codes, dtype=np.int64), list(values)


def clean_interactions(
    reviews: pd.DataFrame,
    known_games: set[int],
    *,
    salt: str,
    clip_quantile: float = 0.999,
) -> tuple[pd.DataFrame, CleanStats]:
    """Parsed reviews → one row per (user, game), sorted by (user, game).

    Output columns: user (hashed), game, hours (clipped, 0 when missing), hours_missing, date (NaT
    when missing), review_id (the kept review). For each (user, game) the review kept is the one
    with the most hours, then the latest date, then the smallest ID (missing values last).

    Built for tens of millions of rows: usernames and dates are factorised first, so each distinct
    value is hashed or parsed once, and rows are ordered with one `np.lexsort` over numbers.
    """
    if not 0.0 < clip_quantile <= 1.0:
        raise ValueError("clip_quantile must be in (0, 1]")
    rows_in = len(reviews)
    no_user = reviews["username"].isna().to_numpy(dtype=bool)
    no_game = reviews["game"].isna().to_numpy(dtype=bool) & ~no_user
    keep = ~no_user & ~no_game
    games_all = reviews["game"].to_numpy(dtype="float64", na_value=np.nan)
    known = np.fromiter(known_games, dtype="int64", count=len(known_games))
    unknown = keep & ~np.isin(np.nan_to_num(games_all, nan=-1).astype("int64"), known)
    keep &= ~unknown
    idx = np.flatnonzero(keep)

    names_codes, names = _factorize(reviews["username"], idx)
    hashed = pd.Series([hash_user(str(name), salt) for name in names], dtype="object")
    user_rank, users_sorted = pd.factorize(hashed, sort=True)
    user = np.asarray(user_rank, dtype="int64")[names_codes]
    game = games_all[idx].astype("int64")
    hours_raw = reviews["hours"].iloc[idx].to_numpy(dtype="float64", na_value=np.nan)
    date_codes, date_values = _factorize(reviews["date"], idx)
    parsed = parse_dates(pd.Series(np.asarray(date_values, dtype="object"), dtype="object"))
    nat = np.datetime64("NaT", "ns")
    date_ns = np.append(parsed.to_numpy(dtype="datetime64[ns]"), nat)[date_codes]
    review_id = reviews["review_id"].iloc[idx].to_numpy(dtype="int64")

    # Most hours, then latest date, then smallest review ID; missing hours and dates sort last.
    hours_key = np.where(np.isnan(hours_raw), np.inf, -hours_raw)
    date_int = date_ns.astype("int64")
    date_key = np.where(np.isnat(date_ns), np.iinfo("int64").max, -date_int)
    order = np.lexsort((review_id, date_key, hours_key, game, user))
    u, g = user[order], game[order]
    first = np.ones(len(order), dtype=bool)
    first[1:] = (u[1:] != u[:-1]) | (g[1:] != g[:-1])
    kept = order[first]
    duplicates = len(order) - len(kept)

    hours = hours_raw[kept]
    missing = np.isnan(hours)
    present = hours[~missing]
    clip = float(np.quantile(present, clip_quantile)) if len(present) else 0.0
    out = pd.DataFrame(
        {
            # Indexing an object array shares the hashed strings instead of copying 35M of them.
            "user": np.asarray(users_sorted, dtype="object")[user[kept]],
            "game": game[kept],
            "hours": np.where(missing, 0.0, np.clip(hours, 0.0, clip)),
            "hours_missing": missing,
            "date": date_ns[kept],
            "review_id": review_id[kept],
        }
    )

    n = len(out)
    dates = out["date"].dropna()
    stats = CleanStats(
        rows_in=rows_in,
        dropped_no_user=int(no_user.sum()),
        dropped_no_game=int(no_game.sum()),
        dropped_unknown_game=int(unknown.sum()),
        duplicates_removed=int(duplicates),
        rows_out=n,
        users=int(out["user"].nunique()),
        games=int(out["game"].nunique()),
        date_coverage=float(len(dates) / n) if n else 0.0,
        hours_coverage=float((~out["hours_missing"]).mean()) if n else 0.0,
        hours_clip=clip,
        date_min=dates.min().strftime("%Y-%m-%d") if len(dates) else None,
        date_max=dates.max().strftime("%Y-%m-%d") if len(dates) else None,
    )
    return out, stats


def _unescape_text(text: str) -> str:
    # Some raw strings are escaped twice ("&amp;amp;"): decode until nothing changes.
    for _ in range(3):
        decoded = html.unescape(text)
        if decoded == text:
            break
        text = decoded
    return text


def unescape(value: object) -> object:
    """Decode HTML entities ("Heroes &amp; Generals"); lists element-wise; None stays None."""
    if isinstance(value, str):
        return _unescape_text(value)
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, list | tuple):
        return [_unescape_text(v) if isinstance(v, str) else v for v in value]
    return value


def clean_games(games: pd.DataFrame) -> pd.DataFrame:
    """Parsed metadata → catalogue sorted by game ID, with `release_year`, a non-empty title and
    HTML entities decoded (the raw metadata has "&amp;" in titles, developers and tags)."""
    df = games.sort_values("game", kind="mergesort").drop_duplicates("game").copy()
    for column in ("title", "developer", "publisher", "genres", "tags", "specs"):
        if column in df:
            df[column] = df[column].map(unescape)
    df["title"] = df["title"].fillna(df["game"].map(lambda g: f"App {g}"))
    year = df["release_date"].astype("str").str.extract(r"((?:19|20)\d\d)", expand=False)
    df["release_year"] = pd.to_numeric(year, errors="coerce").astype("Int64")
    for column in ("genres", "tags", "specs"):
        df[column] = df[column].map(lambda v: list(v) if v is not None else [])
    return df.reset_index(drop=True)

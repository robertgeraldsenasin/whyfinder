"""Shared fixtures: small synthetic raw files in the UCSD format (Python-literal dicts per line)."""

from __future__ import annotations

import gzip
import random
from datetime import date, timedelta
from pathlib import Path

import pytest

GAMES = list(range(10, 25))  # 15 games
UNKNOWN_GAME = 999


def _review_lines(seed: int = 7) -> list[str]:
    rng = random.Random(seed)
    lines: list[str] = []
    start = date(2015, 1, 1)
    for u in range(60):
        for game in rng.sample(GAMES, rng.randint(6, 12)):
            day = start + timedelta(days=rng.randint(0, 4 * 365))
            record: dict[str, object] = {
                "username": f"player {u}",
                "product_id": str(game),
                "date": day.isoformat() if rng.random() > 0.03 else "not a date",
                "text": f"Review by {u} of {game}. Loved the combat.",
                "early_access": False,
                "page": 1,
            }
            if rng.random() > 0.05:
                record["hours"] = round(rng.lognormvariate(2.5, 1.2), 1)
            lines.append(repr(record))
    # edge cases: a duplicate with more hours, an unknown game, a missing user, a malformed line
    lines.append(
        repr(
            {
                "username": "player 0",
                "product_id": "10",
                "hours": 9999.0,
                "date": "2015-06-01",
                "text": "again",
            }
        )
    )
    lines.append(
        repr(
            {
                "username": "player 1",
                "product_id": str(UNKNOWN_GAME),
                "hours": 1.0,
                "date": "2016-01-01",
                "text": "?",
            }
        )
    )
    lines.append(repr({"product_id": "11", "hours": 2.0, "date": "2016-01-01", "text": "anon"}))
    lines.append("{'username': 'broken', 'product_id': ")
    return lines


def _game_lines() -> list[str]:
    tags = ["Roguelike", "Action", "Indie", "Co-op", "Puzzle", "RPG", "Strategy", "Platformer"]
    lines = []
    for i, game in enumerate(GAMES):
        lines.append(
            repr(
                {
                    "id": str(game),
                    "app_name": f"Game {game}",
                    "title": f"Game {game}",
                    "developer": f"Studio {game % 4}",
                    "publisher": f"Publisher {game % 3}",
                    "genres": ["Action", "Indie"],
                    "tags": [tags[i % 8], tags[(i + 3) % 8], "Indie"],
                    "specs": ["Single-player"],
                    "price": "Free To Play" if game == 12 else 9.99 + i,
                    "release_date": f"{2010 + i % 9}-03-0{1 + i % 8}",
                    "early_access": False,
                    "sentiment": "Very Positive",
                    "metascore": 80 if i % 2 else "NA",
                }
            )
        )
    lines.append(repr({"app_name": "No id", "title": "No id"}))
    lines.append(repr({"id": "10", "title": "Duplicate of 10"}))
    return lines


def write_gz(path: Path, lines: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


@pytest.fixture
def raw_dir(tmp_path: Path) -> Path:
    """data/raw with steam_reviews.json.gz and steam_games.json.gz."""
    raw = tmp_path / "data" / "raw"
    write_gz(raw / "steam_reviews.json.gz", _review_lines())
    write_gz(raw / "steam_games.json.gz", _game_lines())
    return raw


PARAMS_YAML = """seed: 1
data:
  source: ucsd
  kcore: 3
  item_cap: 12
  ci_user_fraction: 0.5
  confidence: {alpha: 1.0, eps: 1.0}
  user_salt: test-salt
  hours_clip_quantile: 0.99
  parse_tolerance: 0.01
split:
  valid_quantile: 0.6
  test_quantile: 0.8
  cold_max_train_items: 2
  max_missing_date: 0.10
"""


@pytest.fixture
def params_file(tmp_path: Path) -> Path:
    path = tmp_path / "params.yaml"
    path.write_text(PARAMS_YAML, encoding="utf-8")
    return path


# ---------- the Kaggle catalogue (ADR-0021) ----------
KAGGLE_GAMES = list(range(100, 118))  # 18 games with plays
NEW_GAMES = [5000, 5001]  # in FronkonGames only: released after the play data


def _recommendation_rows(seed: int = 11) -> list[str]:
    rng = random.Random(seed)
    rows = ["app_id,helpful,funny,date,is_recommended,hours,user_id,review_id"]
    review = 0
    start = date(2019, 1, 1)
    for user in range(70):
        for game in rng.sample(KAGGLE_GAMES, rng.randint(5, 11)):
            day = start + timedelta(days=rng.randint(0, 3 * 365))
            recommended = "true" if rng.random() > 0.12 else "false"
            hours = f"{rng.lognormvariate(2.5, 1.2):.1f}"
            votes = f"{rng.randint(0, 3)},{rng.randint(0, 1)}"
            rows.append(f"{game},{votes},{day.isoformat()},{recommended},{hours},{user},{review}")
            review += 1
    rows.append(f"999999,0,0,2020-01-01,true,3.0,1,{review}")  # a game no catalogue knows
    rows.append("100,0,0,2020-01-01,true")  # too few fields: malformed
    return rows


def _kaggle_games_csv() -> list[str]:
    rows = [
        "app_id,title,date_release,win,mac,linux,rating,positive_ratio,user_reviews,"
        "price_final,price_original,discount,steam_deck"
    ]
    for i, game in enumerate(KAGGLE_GAMES):
        released = f"20{12 + i % 10}-05-0{1 + i % 8}"
        price = f"{4.99 + i:.2f}"
        rows.append(
            f"{game},Kaggle Title {game},{released},true,false,false,Very Positive,"
            f"9{i % 10},{100 + i},{price},{price},0.0,true"
        )
    return rows


def _kaggle_meta_lines() -> list[str]:
    import json

    lines = [
        json.dumps(
            {"app_id": g, "description": f"Old description of {g}.", "tags": ["Action", "Indie"]}
        )
        for g in KAGGLE_GAMES
    ]
    lines.append("not json")
    return lines


def _fronkon_games() -> dict[str, dict[str, object]]:
    tags = ["Roguelike", "Co-op", "Puzzle", "RPG", "Strategy", "Survival", "Cozy", "Horror"]
    out: dict[str, dict[str, object]] = {}
    for i, game in enumerate(
        [*KAGGLE_GAMES[:-2], *NEW_GAMES]
    ):  # two Kaggle games lack metadata here
        out[str(game)] = {
            "name": f"Game {game}",
            "release_date": "Jun 1, 2025"
            if game in NEW_GAMES
            else f"Mar {1 + i % 27}, {2012 + i % 14}",
            "price": 0.0 if game == 101 else 9.99 + i,
            "short_description": (
                f"<p>A <b>{tags[i % 8].lower()}</b> game &amp; more about {game}.</p>"
            ),
            "header_image": f"https://cdn.example/{game}/header.jpg",
            "developers": [f"Studio {game % 5}"],
            "publishers": [f"Publisher {game % 3}", "Co-publisher"]
            if i % 4 == 0
            else [f"Publisher {game % 3}"],
            "genres": ["Action", "Early Access"] if i == 3 else ["Action", "Indie"],
            "categories": ["Single-player", "Online Co-op"] if i % 2 else ["Single-player"],
            "tags": {tags[i % 8]: 900, tags[(i + 3) % 8]: 400, "Indie": 400} if i % 5 else [],
            "positive": 1000 + i,
            "negative": 50 + i,
            "metacritic_score": 80 if i % 2 else 0,
        }
    return out


@pytest.fixture
def kaggle_raw_dir(tmp_path: Path) -> Path:
    """data/raw laid out as `whyfinder data fetch` leaves the Kaggle catalogue, plus the UCSD
    reviews it keeps for quotes."""
    import json

    raw = tmp_path / "data" / "raw"
    (raw / "recommendations").mkdir(parents=True)
    (raw / "catalogue").mkdir(parents=True)
    (raw / "recommendations" / "recommendations.csv").write_text(
        "\n".join(_recommendation_rows()) + "\n"
    )
    (raw / "recommendations" / "games.csv").write_text("\n".join(_kaggle_games_csv()) + "\n")
    (raw / "recommendations" / "games_metadata.json").write_text(
        "\n".join(_kaggle_meta_lines()) + "\n"
    )
    (raw / "catalogue" / "games.json").write_text(json.dumps(_fronkon_games()))
    write_gz(raw / "steam_reviews.json.gz", _review_lines())
    return raw

"""The served catalogue (ADR-0022): the model built offline, its rows exported in shards.

The browser engine builds EASE^R itself on the 1,000-game slice (ADR-0015), and that is O(n³): it
cannot go much past 1,500 games. The served catalogue is built here instead, once per data run:

- **Games.** The `played` games with the most train players, plus games released after the train
  cut-off that nobody in the play data has played yet but that Steam players have reviewed at least
  `new_min_reviews` times (the most reviewed first, at most `new_max`). Sorted by game ID.
- **Model.** The same blend as everywhere: EASE^R on the recency-weighted Gram of the played games
  (ADR-0020), the game graph with Π by push over every game, M = β·B/c_B + (1−β)·Π/c_Π with a zero
  diagonal, and each row cut to its `row_k` largest entries. A newer game has no EASE^R row or
  column: it reaches you, and you reach from it, through tags, developers and publishers only.
- **Exactness.** B and Π are rounded to float32 *before* blending and cutting, and those float32
  values are what the shards hold. Both engines rebuild each row as β·(b/c_B) + (1−β)·(π/c_Π) from
  the same numbers, so scores and attributions agree and sum(contributions) == score stays exact.
- **Layout.** The slice's games keep their positions from the slice; every other game is placed at
  the weighted mean of its most similar already-placed games (co-play cosine, or tag cosine for a
  newer game), most-played first, with a small deterministic offset. O(n·k), no randomness.

Files (in `out/`):

    catalogue.json   games (columnar), constants, params, shard layout, build record
    docs.json        a short description per game, for retrieval (the ask box)
    ask.json, ask.bin the ask box's LSA space, quantised (ADR-0023)
    graph.bin        each game's co-play neighbours (float32 cosines): with the tags and studios in
                     catalogue.json it rebuilds the exact graph Π was computed on
    rows/NNN.bin     the rows of games [NNN·S, (NNN+1)·S), little-endian:
                     uint32 count; uint32 offsets[count + 1]; then uint32 cols[total],
                     float32 b[total], float32 pi[total]; each row's entries by column
"""

from __future__ import annotations

import itertools
import json
import math
import re
import struct
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from whyfinder.core.blend import scale_constant
from whyfinder.core.ease import ease
from whyfinder.export.demo import cosine, gram, top_games
from whyfinder.graph.build import (
    GameInfo,
    Graph,
    Weights,
    build_graph_from_coplay,
    coplay_neighbours,
)
from whyfinder.graph.ppr import keep_top, push
from whyfinder.rag.games import build as build_games_index
from whyfinder.rag.games import encode_dense
from whyfinder.rag.lsa import Lsa

CATALOGUE_VERSION = 1
GOLDEN_ANGLE = math.pi * (3.0 - math.sqrt(5.0))


@dataclass(frozen=True)
class CatalogueParams:
    """params.yaml `catalogue`, plus the model settings it shares with the slice."""

    played: int
    new_min_reviews: int
    new_max: int
    row_k: int
    shard_games: int
    layout_neighbors: int
    lam: float
    beta: float
    alpha: float
    eps: float
    top_m: int
    tags_per_game: int
    coplay_per_game: int
    weights: Weights
    half_life: float | None
    lsa_dim: int = 64
    lsa_min_df: int = 2
    seed: int = 0


@dataclass
class Catalogue:
    """Everything the exporter writes; rows hold raw (float32-exact) B and Π values."""

    ids: np.ndarray
    played: np.ndarray
    plays: np.ndarray
    pos: np.ndarray
    cols: list[np.ndarray]
    b: list[np.ndarray]
    pi: list[np.ndarray]
    c_B: float
    c_Pi: float
    graph: Graph
    users: int
    coplay: list[list[tuple[int, float]]] = field(default_factory=list)
    record: dict[str, Any] = field(default_factory=dict)

    @property
    def n(self) -> int:
        return len(self.ids)

    def m_row(self, j: int, beta: float) -> tuple[np.ndarray, np.ndarray]:
        """Row j of the served M as (columns, values), the way both engines compute it."""
        values = beta * (self.b[j] / self.c_B) + (1.0 - beta) * (self.pi[j] / self.c_Pi)
        return self.cols[j], values


def _released_after(games: pd.DataFrame, cutoff: pd.Timestamp) -> np.ndarray:
    """Whether each game came out on or after `cutoff`: its release date, or the last day of its
    release year when only the year parses."""
    from whyfinder.data.clean import parse_dates

    dates = parse_dates(games["release_date"].astype("object"))
    if "release_year" in games:
        years = pd.to_numeric(games["release_year"], errors="coerce")
        year_end = pd.to_datetime({"year": years, "month": 12, "day": 31}, errors="coerce")
        dates = dates.fillna(year_end)
    return (dates >= cutoff).to_numpy(dtype=bool)


def select_games(
    train: pd.DataFrame,
    games: pd.DataFrame,
    *,
    played: int,
    new_min_reviews: int,
    new_max: int,
    cutoff: str,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(ids sorted ascending, played mask, train players per game) for the served catalogue."""
    top = top_games(train, played)
    plays = dict(zip(top["game"].tolist(), top["train_count"].tolist(), strict=True))
    seen = set(train["game"].unique().tolist())
    reviews = games.get("positive", pd.Series(0, index=games.index)).fillna(0) + games.get(
        "negative", pd.Series(0, index=games.index)
    ).fillna(0)
    fresh = (
        ~games["game"].isin(seen)
        & _released_after(games, pd.Timestamp(cutoff))
        & (reviews.to_numpy() >= new_min_reviews)
    )
    candidates = games.loc[fresh, ["game"]].assign(reviews=reviews[fresh].to_numpy())
    candidates = candidates.sort_values(
        ["reviews", "game"], ascending=[False, True], kind="mergesort"
    )
    new_ids = candidates["game"].head(new_max).to_numpy(dtype=np.int64)
    ids = np.sort(np.concatenate([top["game"].to_numpy(dtype=np.int64), new_ids]))
    is_played = np.isin(ids, top["game"].to_numpy())
    return ids, is_played, np.array([plays.get(int(g), 0) for g in ids], dtype=np.int64)


def tag_cosine_neighbours(
    tags: Sequence[Sequence[str]], sources: np.ndarray, targets: np.ndarray, k: int
) -> list[list[tuple[int, float]]]:
    """For each game in `sources`, its `k` most similar games in `targets` by tf-idf cosine over
    tags (ties by index); indices are catalogue indices."""
    import scipy.sparse as sp

    vocab: dict[str, int] = {}
    for t in tags:
        for tag in t:
            vocab.setdefault(tag, len(vocab))
    df = np.zeros(len(vocab))
    for t in tags:
        for tag in set(t):
            df[vocab[tag]] += 1
    idf = np.log(1.0 + len(tags) / np.maximum(df, 1.0))

    def matrix(index: np.ndarray) -> Any:
        rows, cols, vals = [], [], []
        for r, i in enumerate(index):
            for tag in dict.fromkeys(tags[i]):
                rows.append(r)
                cols.append(vocab[tag])
                vals.append(idf[vocab[tag]])
        m = sp.csr_matrix((vals, (rows, cols)), shape=(len(index), len(vocab)))
        norms = np.sqrt(np.asarray(m.multiply(m).sum(axis=1)).ravel())
        return sp.diags(1.0 / np.maximum(norms, 1e-12)) @ m

    if len(sources) == 0 or len(targets) == 0:
        return [[] for _ in sources]
    sim = (matrix(sources) @ matrix(targets).T).toarray()
    out = []
    columns = np.arange(len(targets))
    for row in sim:
        order = np.lexsort((columns, -row))[:k]
        out.append([(int(targets[c]), float(row[c])) for c in order if row[c] > 0.0])
    return out


def place(
    anchors: dict[int, tuple[float, float]],
    ids: np.ndarray,
    order: Sequence[int],
    neighbours: Sequence[Sequence[tuple[int, float]]],
) -> np.ndarray:
    """Positions in [0.02, 0.98]²: anchors where given, others at the weighted mean of their placed
    neighbours, visited in `order`, nudged off it by a golden-angle offset."""
    n = len(ids)
    pos = np.full((n, 2), np.nan)
    for i, g in enumerate(ids):
        if int(g) in anchors:
            pos[i] = anchors[int(g)]
    placed = ~np.isnan(pos[:, 0])
    for rank, i in enumerate(order):
        if placed[i]:
            continue
        near = [(j, w) for j, w in neighbours[i] if placed[j] and w > 0.0]
        if near:
            weight = np.array([w for _, w in near])
            centre = (pos[[j for j, _ in near]] * weight[:, None]).sum(axis=0) / weight.sum()
        else:
            centre = np.array([0.5, 0.5])
        angle = GOLDEN_ANGLE * (rank + 1)
        radius = 0.006 + 0.010 * ((rank * 0.618034) % 1.0)
        pos[i] = np.clip(centre + radius * np.array([math.cos(angle), math.sin(angle)]), 0.02, 0.98)
        placed[i] = True
    return pos


def build_catalogue(
    train: pd.DataFrame,
    games: pd.DataFrame,
    *,
    params: CatalogueParams,
    cutoff: str,
    anchors: dict[int, tuple[float, float]],
) -> Catalogue:
    """Select the games, build the model, cut the rows and lay the games out."""
    t0 = time.perf_counter()
    ids, is_played, plays = select_games(
        train,
        games,
        played=params.played,
        new_min_reviews=params.new_min_reviews,
        new_max=params.new_max,
        cutoff=cutoff,
    )
    n = len(ids)
    played_idx = np.flatnonzero(is_played)
    played_ids = ids[played_idx]
    G, users = gram(train, played_ids, params.half_life)
    G = np.asarray(G, dtype=np.float64)
    # Co-play neighbours first, so S is freed before EASE^R needs its working copies.
    S = cosine(G)
    coplay: list[list[tuple[int, float]]] = [[] for _ in range(n)]
    for p, row in enumerate(coplay_neighbours(S, params.coplay_per_game)):
        # float32 cosines, as graph.bin stores them, so the graph rebuilt from it is identical.
        coplay[played_idx[p]] = [(int(played_idx[q]), float(np.float32(S[p, q]))) for q in row]
    del S
    t1 = time.perf_counter()
    B = ease(G, params.lam).astype(np.float32).astype(np.float64)
    del G
    t2 = time.perf_counter()
    meta = games.set_index("game").loc[ids]
    tags = [[str(t) for t in list(v)[: params.tags_per_game]] for v in meta["tags"]]
    infos = [
        GameInfo(tags=t, developer=_text(d), publisher=_text(p))
        for t, d, p in zip(tags, meta["developer"], meta["publisher"], strict=True)
    ]
    graph = build_graph_from_coplay(
        infos, coplay, weights=params.weights, tags_per_game=params.tags_per_game
    )
    t3 = time.perf_counter()

    pi_cols: list[np.ndarray] = []
    pi_vals: list[np.ndarray] = []
    losses = np.zeros(n)
    for g in range(n):
        est = push(graph, g, alpha=params.alpha, eps=params.eps).p[:n].copy()
        est[g] = 0.0
        kept = keep_top(est, params.top_m)
        total = float(est[est > 0.0].sum())
        losses[g] = float(est[(est > 0.0) & (kept == 0.0)].sum()) / total if total > 0.0 else 0.0
        nonzero = np.flatnonzero(kept)
        pi_cols.append(nonzero)
        pi_vals.append(kept[nonzero].astype(np.float32).astype(np.float64))
    t4 = time.perf_counter()

    c_B = scale_constant(B)
    every_pi = np.abs(np.concatenate(pi_vals)) if pi_vals else np.zeros(0)
    every_pi = np.sort(every_pi[every_pi > 0.0])
    c_Pi = float(every_pi[max(math.ceil(0.99 * every_pi.size) - 1, 0)]) if every_pi.size else 1.0

    position = np.full(n, -1)
    position[played_idx] = np.arange(len(played_idx))
    out_cols, out_b, out_pi = [], [], []
    columns = np.arange(n)
    for j in range(n):
        b_full = np.zeros(n)
        if is_played[j]:
            b_full[played_idx] = B[position[j]]
        pi_full = np.zeros(n)
        pi_full[pi_cols[j]] = pi_vals[j]
        m = params.beta * (b_full / c_B) + (1.0 - params.beta) * (pi_full / c_Pi)
        m[j] = 0.0
        order = np.lexsort((columns, -np.abs(m)))[: params.row_k]
        keep = np.sort(order[m[order] != 0.0])
        out_cols.append(keep.astype(np.int64))
        out_b.append(b_full[keep])
        out_pi.append(pi_full[keep])
    del B
    t5 = time.perf_counter()

    new_idx = np.flatnonzero(~is_played)
    neighbours: list[list[tuple[int, float]]] = [list(row) for row in coplay]
    for i, near in zip(
        new_idx,
        tag_cosine_neighbours(tags, new_idx, played_idx, params.layout_neighbors),
        strict=True,
    ):
        neighbours[i] = near
    visit = sorted(range(n), key=lambda i: (-int(plays[i]), int(ids[i])))
    pos = place(anchors, ids, visit, neighbours)
    t6 = time.perf_counter()

    record = {
        "games": n,
        "played": int(is_played.sum()),
        "new": int((~is_played).sum()),
        "users": users,
        "graph_nodes": graph.n_nodes,
        "graph_edges": int(len(graph.indices) // 2),
        "row_entries_mean": float(np.mean([len(c) for c in out_cols])) if out_cols else 0.0,
        "pi_truncation_loss": {
            "mean": float(losses.mean()) if n else 0.0,
            "max": float(losses.max()) if n else 0.0,
        },
        "seconds": {
            "gram": round(t1 - t0, 1),
            "ease": round(t2 - t1, 1),
            "graph": round(t3 - t2, 1),
            "pi": round(t4 - t3, 1),
            "rows": round(t5 - t4, 1),
            "layout": round(t6 - t5, 1),
        },
    }
    return Catalogue(
        ids=ids,
        played=is_played,
        plays=plays,
        pos=pos,
        cols=out_cols,
        b=out_b,
        pi=out_pi,
        c_B=c_B,
        c_Pi=c_Pi,
        graph=graph,
        users=users,
        coplay=coplay,
        record=record,
    )


#: Steam's usual address for a game's header image; the browser builds it from the game's ID.
_USUAL_ART = re.compile(
    r"^https://[a-z.]+\.steamstatic\.com/(?:store_item_assets/)?steam/apps/(\d+)/header\.jpg$"
)
_STEAM_ART = re.compile(r"^https://([a-z.]+\.steamstatic\.com)/(\S+)$")


def steam_art(game: int, url: object) -> str | None:
    """Where a game's header image is, when the usual address will not find it (ADR-0024): newer
    games keep theirs under a hashed path. None for the usual address, an image off Steam's CDN, or
    none at all; otherwise the address without its scheme and query."""
    text = _text(url)
    if not text:
        return None
    base = text.split("?", 1)[0]
    usual = _USUAL_ART.match(base)
    if usual and int(usual.group(1)) == game:
        return None
    steam = _STEAM_ART.match(base)
    return f"{steam.group(1)}/{steam.group(2)}" if steam else None


def _text(value: object) -> str | None:
    if value is None or (isinstance(value, float) and math.isnan(value)) or value is pd.NA:
        return None
    text = str(value).strip()
    return text or None


def encode_shard(
    cols: Sequence[np.ndarray], b: Sequence[np.ndarray], pi: Sequence[np.ndarray]
) -> bytes:
    """One shard's bytes (see the module docstring)."""
    count = len(cols)
    offsets = np.zeros(count + 1, dtype="<u4")
    offsets[1:] = np.cumsum([len(c) for c in cols])
    parts = [
        struct.pack("<I", count),
        offsets.tobytes(),
        (np.concatenate(cols) if count else np.zeros(0)).astype("<u4").tobytes(),
        (np.concatenate(b) if count else np.zeros(0)).astype("<f4").tobytes(),
        (np.concatenate(pi) if count else np.zeros(0)).astype("<f4").tobytes(),
    ]
    return b"".join(parts)


def decode_shard(data: bytes) -> tuple[list[np.ndarray], list[np.ndarray], list[np.ndarray]]:
    """The inverse of `encode_shard`, values back in float64."""
    (count,) = struct.unpack_from("<I", data, 0)
    offsets = np.frombuffer(data, dtype="<u4", count=count + 1, offset=4).astype(np.int64)
    total = int(offsets[-1])
    start = 4 + 4 * (count + 1)
    cols = np.frombuffer(data, dtype="<u4", count=total, offset=start).astype(np.int64)
    b = np.frombuffer(data, dtype="<f4", count=total, offset=start + 4 * total).astype(np.float64)
    pi = np.frombuffer(data, dtype="<f4", count=total, offset=start + 8 * total).astype(np.float64)
    if len(data) != start + 12 * total:
        raise ValueError(f"shard is {len(data)} bytes, expected {start + 12 * total}")
    cut = list(itertools.pairwise(offsets.tolist()))
    return [cols[a:z] for a, z in cut], [b[a:z] for a, z in cut], [pi[a:z] for a, z in cut]


def encode_coplay(coplay: Sequence[Sequence[tuple[int, float]]]) -> bytes:
    """graph.bin: each game's chosen co-play neighbours, laid out like a shard without its third
    array: uint32 count; uint32 offsets[count + 1]; uint32 targets[total]; float32 cos[total]."""
    count = len(coplay)
    offsets = np.zeros(count + 1, dtype="<u4")
    offsets[1:] = np.cumsum([len(row) for row in coplay])
    targets = np.array([j for row in coplay for j, _ in row], dtype="<u4")
    cosines = np.array([w for row in coplay for _, w in row], dtype="<f4")
    return struct.pack("<I", count) + offsets.tobytes() + targets.tobytes() + cosines.tobytes()


def decode_coplay(data: bytes) -> list[list[tuple[int, float]]]:
    """The inverse of `encode_coplay`."""
    (count,) = struct.unpack_from("<I", data, 0)
    offsets = np.frombuffer(data, dtype="<u4", count=count + 1, offset=4).astype(np.int64)
    total = int(offsets[-1])
    start = 4 + 4 * (count + 1)
    if len(data) != start + 8 * total:
        raise ValueError(f"graph.bin is {len(data)} bytes, expected {start + 8 * total}")
    targets = np.frombuffer(data, dtype="<u4", count=total, offset=start)
    cosines = np.frombuffer(data, dtype="<f4", count=total, offset=start + 4 * total)
    return [
        [(int(targets[k]), float(cosines[k])) for k in range(a, z)]
        for a, z in itertools.pairwise(offsets.tolist())
    ]


def write_catalogue(
    cat: Catalogue,
    games: pd.DataFrame,
    out: Path,
    *,
    params: CatalogueParams,
    model_params: dict[str, Any],
    split: dict[str, Any],
    source: str,
) -> dict[str, Any]:
    """Write catalogue.json, docs.json, graph.bin and the row shards; returns the manifest.

    Each game's tags are its first `tags_per_game`, the ones the graph was built from, so the graph
    rebuilt from these files is exactly the one Π was computed on."""
    tags_shown = params.tags_per_game
    out.mkdir(parents=True, exist_ok=True)
    rows_dir = out / "rows"
    rows_dir.mkdir(exist_ok=True)
    for old in rows_dir.glob("*.bin"):
        old.unlink()
    size = params.shard_games
    shards = math.ceil(cat.n / size)
    for s in range(shards):
        a, z = s * size, min((s + 1) * size, cat.n)
        (rows_dir / f"{s:03d}.bin").write_bytes(
            encode_shard(cat.cols[a:z], cat.b[a:z], cat.pi[a:z])
        )

    meta = games.set_index("game").loc[cat.ids]
    names: dict[str, list[str]] = {"tags": [], "genres": [], "studios": []}
    index: dict[str, dict[str, int]] = {k: {} for k in names}

    def code(kind: str, value: str | None) -> int:
        if value is None:
            return -1
        table = index[kind]
        if value not in table:
            table[value] = len(names[kind])
            names[kind].append(value)
        return table[value]

    columns: dict[str, list[Any]] = {
        k: []
        for k in (
            "id",
            "title",
            "developer",
            "publisher",
            "tags",
            "genres",
            "year",
            "price",
            "plays",
            "reviews",
            "positive",
            "x",
            "y",
            "new",
            "art",
        )
    }
    docs: list[str] = []
    for i, g in enumerate(cat.ids):
        row = meta.loc[g]
        year = _number(row.get("release_year"))
        price = _number(row.get("price"))
        positive = _number(row.get("positive")) or 0
        negative = _number(row.get("negative")) or 0
        columns["id"].append(int(g))
        columns["title"].append(str(row["title"]))
        columns["developer"].append(code("studios", _text(row.get("developer"))))
        columns["publisher"].append(code("studios", _text(row.get("publisher"))))
        columns["tags"].append(
            [code("tags", str(t)) for t in list(row.get("tags", []))[:tags_shown]]
        )
        columns["genres"].append([code("genres", str(t)) for t in list(row.get("genres", []))])
        columns["year"].append(int(year) if year is not None else None)
        columns["price"].append(round(float(price), 2) if price is not None else None)
        columns["plays"].append(int(cat.plays[i]))
        columns["reviews"].append(int(positive + negative))
        columns["positive"].append(
            round(positive / (positive + negative), 3) if positive + negative else None
        )
        columns["x"].append(round(float(cat.pos[i, 0]), 5))
        columns["y"].append(round(float(cat.pos[i, 1]), 5))
        columns["new"].append(not bool(cat.played[i]))
        columns["art"].append(steam_art(int(g), row.get("image")))
        docs.append(_text(row.get("description")) or "")

    manifest = {
        "version": CATALOGUE_VERSION,
        "source": source,
        "split": {"t1": split.get("t1"), "method": split.get("method")},
        "users": cat.users,
        "n": cat.n,
        "params": model_params,
        "rowK": params.row_k,
        "cB": cat.c_B,
        "cPi": cat.c_Pi,
        "shards": {"games": size, "count": shards, "path": "rows/{shard}.bin"},
        "names": names,
        "games": columns,
        "build": cat.record,
    }
    (out / "graph.bin").write_bytes(encode_coplay(cat.coplay))
    (out / "docs.json").write_text(
        json.dumps({"ids": columns["id"], "docs": docs}, separators=(",", ":"), ensure_ascii=False)
        + "\n"
    )
    # The ask box's LSA space, so the browser retrieves by meaning as the API does (ADR-0023).
    records = [
        {
            "title": columns["title"][i],
            "tags": [names["tags"][k] for k in columns["tags"][i]],
            "genres": [names["genres"][k] for k in columns["genres"][i]],
            "developer": names["studios"][columns["developer"][i]]
            if columns["developer"][i] >= 0
            else None,
            "publisher": names["studios"][columns["publisher"][i]]
            if columns["publisher"][i] >= 0
            else None,
        }
        for i in range(cat.n)
    ]
    manifest["ask"] = write_ask_space(
        out, records, docs, dim=params.lsa_dim, min_df=params.lsa_min_df, seed=params.seed
    )
    (out / "catalogue.json").write_text(
        json.dumps(manifest, separators=(",", ":"), ensure_ascii=False) + "\n"
    )
    return manifest


def _number(value: object) -> float | None:
    if value is None or value is pd.NA:
        return None
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) else number


@dataclass(frozen=True)
class Exported:
    """A catalogue read back from its files: what the API serves (ADR-0022)."""

    manifest: dict[str, Any]
    games: list[dict[str, Any]]
    cols: list[np.ndarray]
    b: list[np.ndarray]
    pi: list[np.ndarray]
    coplay: list[list[tuple[int, float]]]
    descriptions: list[str]


def write_ask_space(
    out: Path,
    games: Sequence[dict[str, Any]],
    descriptions: Sequence[str],
    *,
    dim: int,
    min_df: int,
    seed: int,
) -> dict[str, int]:
    """ask.json and ask.bin: the LSA space of the games' documents, quantised (ADR-0023). Both the
    API and the browser embed questions in this one space."""
    index = build_games_index(games, descriptions, dim=dim, min_df=min_df, seed=seed)
    assert isinstance(index.dense, Lsa)
    meta, payload = encode_dense(index.dense, index.unit)
    (out / "ask.json").write_text(
        json.dumps(meta, separators=(",", ":"), ensure_ascii=False) + "\n"
    )
    (out / "ask.bin").write_bytes(payload)
    return {"dim": int(meta["dim"]), "terms": len(meta["terms"])}


def read_catalogue(directory: Path) -> Exported:
    """Read catalogue.json, docs.json, graph.bin and every shard; games come back as the records
    the slice uses (title, studios, tags, genres, year, price, plays) plus reviews and `new`."""
    manifest = json.loads((directory / "catalogue.json").read_text(encoding="utf-8"))
    n, g, names = int(manifest["n"]), manifest["games"], manifest["names"]

    def studio(k: int) -> str | None:
        return names["studios"][k] if k >= 0 else None

    games = [
        {
            "id": g["id"][i],
            "title": g["title"][i],
            "developer": studio(g["developer"][i]),
            "publisher": studio(g["publisher"][i]),
            "tags": [names["tags"][k] for k in g["tags"][i]],
            "genres": [names["genres"][k] for k in g["genres"][i]],
            "year": g["year"][i],
            "price": g["price"][i],
            "plays": g["plays"][i],
            "reviews": g["reviews"][i],
            "positive": g["positive"][i],
            "new": g["new"][i],
            "x": g["x"][i],
            "y": g["y"][i],
        }
        for i in range(n)
    ]
    cols: list[np.ndarray] = []
    b: list[np.ndarray] = []
    pi: list[np.ndarray] = []
    for s in range(int(manifest["shards"]["count"])):
        name = str(manifest["shards"]["path"]).replace("{shard}", f"{s:03d}")
        c, bb, pp = decode_shard((directory / name).read_bytes())
        cols += c
        b += bb
        pi += pp
    if len(cols) != n:
        raise ValueError(f"the shards hold {len(cols)} rows for {n} games")
    docs = json.loads((directory / "docs.json").read_text(encoding="utf-8"))
    if docs["ids"] != g["id"]:
        raise ValueError("docs.json and catalogue.json list different games")
    return Exported(
        manifest=manifest,
        games=games,
        cols=cols,
        b=b,
        pi=pi,
        coplay=decode_coplay((directory / "graph.bin").read_bytes()),
        descriptions=[str(d) for d in docs["docs"]],
    )

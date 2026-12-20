"""The ask box (ADR-0023, FR-24): retrieval over the catalogue's games, fused with your taste, and
answers built only from what was retrieved.

**Retrieve.** Every game is a document: its title and tags (each counted twice, since they say
most about it), its genres, its studios and its short description. A question is scored two ways:
BM25 on the words (FR-14) and cosine in an LSA space learnt from the same documents (FR-15, exact
search: at tens of thousands of games it takes milliseconds, so the HNSW index stays with the
review sentences). The two rankings are fused by reciprocal rank fusion.

**Augment.** With games in your sky, that ranking is fused again, by the same rule, with the
model's ranking of every game by its score from your games, so a pick both matches your words and
sits close to your taste. Each pick keeps its evidence: the words it matched and in which fields,
and its exact contributions from your games (FR-10).

**Generate.** See `answer.py`: sentences are built from that evidence, and a model may only reword
them under the claim checker's eye.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from whyfinder.rag import bm25 as bm25_module
from whyfinder.rag import lsa as lsa_module
from whyfinder.rag.fuse import rrf
from whyfinder.rag.text import tokenize

FIELDS = ("title", "tags", "genres", "studios", "description")


@dataclass(frozen=True)
class Match:
    """A query word found in a game's document, and the fields it was found in."""

    term: str
    fields: tuple[str, ...]


@dataclass(frozen=True)
class Hit:
    """One retrieved game: its fused score, its rank on each side (1-based, None if absent), and
    which query words it matched."""

    game: int
    score: float
    sparse_rank: int | None
    dense_rank: int | None
    matches: tuple[Match, ...]


#: Words every game document is full of, which say nothing about which game you mean.
GAME_STOP_WORDS = frozenset({"game", "games"})


def words(text: str) -> list[str]:
    """`tokenize` with hyphens joined first, as game vocabulary wants ("Co-op" and "co-op" are
    "coop", "Rogue-like" is "roguelike", "Sci-fi" is "scifi"), and without "game" and "games"."""
    return [w for w in tokenize(text.replace("-", "")) if w not in GAME_STOP_WORDS]


def field_tokens(game: dict[str, Any], description: str) -> dict[str, list[str]]:
    """Each field of a game's document, tokenised."""
    studios = " ".join(s for s in (game.get("developer"), game.get("publisher")) if s)
    return {
        "title": words(str(game.get("title") or "")),
        "tags": words(" ".join(game.get("tags") or [])),
        "genres": words(" ".join(game.get("genres") or [])),
        "studios": words(studios),
        "description": words(description or ""),
    }


def document(fields: dict[str, list[str]]) -> list[str]:
    """The BM25 and LSA document: title and tags twice, the other fields once."""
    return (
        fields["title"] * 2
        + fields["tags"] * 2
        + fields["genres"]
        + fields["studios"]
        + fields["description"]
    )


@dataclass(frozen=True)
class Dense:
    """The LSA side as it is shipped with the catalogue, so the browser can retrieve by meaning too
    (ADR-0023): each term's direction quantised to int8 with its own scale, its idf as float32, and
    each game's unit vector quantised to int8 (×1/127). Both twins embed a question from these same
    numbers: tf-idf (1 + ln count)·idf, projected, normalised; a game's score is the dot product
    with its quantised vector."""

    vocabulary: dict[str, int]
    idf: np.ndarray  # float32-exact
    components: np.ndarray  # terms × d: int8 × per-term float32 scale
    unit: np.ndarray  # games × d: int8 / 127

    def embed(self, documents: list[list[str]]) -> np.ndarray:
        out = np.zeros((len(documents), self.components.shape[1]))
        for r, doc in enumerate(documents):
            counts: dict[int, int] = {}
            for term in doc:
                t = self.vocabulary.get(term)
                if t is not None:
                    counts[t] = counts.get(t, 0) + 1
            for t in sorted(counts):
                out[r] += (1.0 + np.log(counts[t])) * float(self.idf[t]) * self.components[t]
            norm = float(np.linalg.norm(out[r]))
            if norm > 0.0:
                out[r] /= norm
        return out


def encode_dense(lsa: lsa_module.Lsa, unit: np.ndarray) -> tuple[dict[str, Any], bytes]:
    """ask.json and ask.bin: the terms (in index order), their float32 idf and scales, then int8
    term directions (terms × d) and int8 game vectors (games × d), little-endian."""
    comps = np.asarray(lsa.components, dtype=np.float64)
    peak = np.abs(comps).max(axis=1) if comps.size else np.zeros(0)
    scale = np.where(peak > 0.0, peak / 127.0, 1.0).astype(np.float32)
    q = np.clip(np.rint(comps / scale[:, None].astype(np.float64)), -127, 127).astype(np.int8)
    u = np.clip(np.rint(np.asarray(unit) * 127.0), -127, 127).astype(np.int8)
    terms = sorted(lsa.vocabulary, key=lsa.vocabulary.__getitem__)
    meta = {
        "dim": int(comps.shape[1]),
        "games": int(u.shape[0]),
        "terms": terms,
        "idf": [float(x) for x in lsa.idf.astype(np.float32)],
        "scales": [float(x) for x in scale],
    }
    return meta, q.tobytes() + u.tobytes()


def decode_dense(meta: dict[str, Any], payload: bytes) -> Dense:
    """The inverse of `encode_dense`, values as both engines use them (float64)."""
    d, n, terms = int(meta["dim"]), int(meta["games"]), list(meta["terms"])
    if len(payload) != d * (len(terms) + n):
        raise ValueError(f"ask.bin is {len(payload)} bytes, expected {d * (len(terms) + n)}")
    q = np.frombuffer(payload, dtype=np.int8, count=len(terms) * d).reshape(len(terms), d)
    u = np.frombuffer(payload, dtype=np.int8, offset=len(terms) * d).reshape(n, d)
    scale = np.asarray(meta["scales"], dtype=np.float32).astype(np.float64)
    return Dense(
        vocabulary={t: i for i, t in enumerate(terms)},
        idf=np.asarray(meta["idf"], dtype=np.float32).astype(np.float64),
        components=q.astype(np.float64) * scale[:, None],
        unit=u.astype(np.float64) / 127.0,
    )


@dataclass(frozen=True)
class GameIndex:
    sparse: bm25_module.Bm25
    dense: lsa_module.Lsa | Dense
    unit: np.ndarray  # games × dim, unit rows (zeros for a game with no known word)
    fields: list[dict[str, frozenset[str]]]

    @property
    def size(self) -> int:
        return self.sparse.size

    def matches(self, game: int, terms: Sequence[str]) -> tuple[Match, ...]:
        out = []
        for term in dict.fromkeys(terms):
            where = tuple(f for f in FIELDS if term in self.fields[game][f])
            if where:
                out.append(Match(term, where))
        return tuple(out)

    def search(
        self,
        query: str,
        k: int = 200,
        *,
        allowed: np.ndarray | None = None,
        rrf_k: int = 60,
        min_cosine: float = 0.2,
    ) -> list[Hit]:
        """The `k` best games for a question, BM25 and LSA fused by RRF; ties by game index.

        `allowed` (a boolean mask) keeps only games that pass the filters. On the dense side only
        games at least `min_cosine` from the question count: in an LSA space nearly everything is
        a little similar to everything."""
        terms = words(query)
        if not terms:
            return []
        among = np.flatnonzero(allowed) if allowed is not None else None
        sparse = [d for d, _ in self.sparse.top(terms, k, among)]
        q = self.dense.embed([terms])[0]
        dense: list[int] = []
        if q.any():
            cos = self.unit @ q
            docs = np.arange(self.size) if among is None else among
            docs = docs[cos[docs] >= min_cosine]
            dense = [int(d) for d in docs[np.lexsort((docs, -cos[docs]))][:k]]
        s_rank = {d: r for r, d in enumerate(sparse, start=1)}
        d_rank = {d: r for r, d in enumerate(dense, start=1)}
        fused = rrf([sparse, dense], k=rrf_k)[:k]
        return [Hit(d, s, s_rank.get(d), d_rank.get(d), self.matches(d, terms)) for d, s in fused]


def build(
    games: Sequence[dict[str, Any]],
    descriptions: Sequence[str],
    *,
    dim: int = 128,
    min_df: int = 2,
    k1: float = 1.2,
    b: float = 0.75,
    seed: int = 0,
) -> GameIndex:
    """Index the catalogue's games (one document each, in catalogue order)."""
    if len(games) != len(descriptions):
        raise ValueError("one description per game")
    per_game = [field_tokens(g, d) for g, d in zip(games, descriptions, strict=True)]
    docs = [document(f) for f in per_game]
    dense = lsa_module.fit(docs, dim=dim, min_df=min_df, seed=seed)
    return GameIndex(
        sparse=bm25_module.build(docs, k1=k1, b=b),
        dense=dense,
        unit=dense.embed(docs),
        fields=[{f: frozenset(tokens[f]) for f in FIELDS} for tokens in per_game],
    )


def with_taste(
    hits: Sequence[Hit],
    scores: np.ndarray | None,
    owned: set[int],
    *,
    rrf_k: int = 60,
    depth: int = 200,
) -> list[tuple[int, float]]:
    """Retrieved games (owned removed) re-ranked by RRF of the retrieval ranking and the model's
    ranking by score (positive scores only, ties by index). Without scores, the retrieval order.
    Only retrieved games are returned: the words decide what is eligible, taste how it is ordered.
    """
    retrieved = [h.game for h in hits if h.game not in owned]
    if scores is None or not np.any(scores > 0.0):
        return [(h.game, h.score) for h in hits if h.game not in owned]
    pool = np.array(retrieved, dtype=np.int64)
    liked = pool[scores[pool] > 0.0]
    taste = [int(i) for i in liked[np.lexsort((liked, -scores[liked]))][:depth]]
    allowed = set(retrieved)
    return [(d, s) for d, s in rrf([retrieved, taste], k=rrf_k) if d in allowed]


def build_with_dense(
    games: Sequence[dict[str, Any]],
    descriptions: Sequence[str],
    dense: Dense,
    *,
    k1: float = 1.2,
    b: float = 0.75,
) -> GameIndex:
    """The index with BM25 built here and the shipped LSA space (what the browser uses too)."""
    if len(games) != len(descriptions) or len(games) != dense.unit.shape[0]:
        raise ValueError("one description and one game vector per game")
    per_game = [field_tokens(g, d) for g, d in zip(games, descriptions, strict=True)]
    return GameIndex(
        sparse=bm25_module.build([document(f) for f in per_game], k1=k1, b=b),
        dense=dense,
        unit=dense.unit,
        fields=[{f: frozenset(tokens[f]) for f in FIELDS} for tokens in per_game],
    )

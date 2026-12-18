"""What the API serves: the glass-box model built by the Python core on the demo slice.

It is the same model the browser engine runs (the slice and params the goldens are made from), so a
pick and its reasons from the API equal the demo's for the same games. Histories from the API carry
no play time, so every liked game gets the confidence of zero hours.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from whyfinder.core.blend import confidence
from whyfinder.core.blend import score as score_history
from whyfinder.core.rows import RowMatrix
from whyfinder.explain.attributions import Contribution, attributions
from whyfinder.explain.counterfactual import Counterfactual, greedy
from whyfinder.explain.paths import Path as GraphPath
from whyfinder.explain.paths import related_by
from whyfinder.export.catalogue import Exported, read_catalogue
from whyfinder.export.model import Model, build_model, dpp_features, model_params
from whyfinder.graph.build import GameInfo, Graph, Weights, build_graph_from_coplay
from whyfinder.params import load_params
from whyfinder.rag.answer import PickFacts, Wording, answer, shares
from whyfinder.rag.games import GameIndex, Hit, build_with_dense, decode_dense, with_taste
from whyfinder.rag.games import build as build_games_index
from whyfinder.rag.reviews import ReviewIndex
from whyfinder.rag.reviews import build as build_reviews
from whyfinder.rerank.dpp import SparseVector, tfidf_vectors
from whyfinder.rerank.pipeline import Recommendation, recommend

MODEL_VERSION = "blend-slice-1"
CATALOGUE_MODEL_VERSION = "blend-catalogue-1"


@dataclass(frozen=True)
class CatalogueModel:
    """The served catalogue read back from its files (ADR-0022): the fields the endpoints read from
    the slice's `Model`, with M, B and Π kept as sparse rows."""

    params: dict[str, Any]
    games: list[dict[str, Any]]
    M: RowMatrix
    B: RowMatrix
    Pi: RowMatrix
    graph: Graph
    vectors: list[SparseVector]
    c_B: float
    c_Pi: float

    @property
    def game_ids(self) -> list[int]:
        return [int(g["id"]) for g in self.games]

    @classmethod
    def from_export(cls, e: Exported) -> CatalogueModel:
        p = e.manifest["params"]
        beta, c_B, c_Pi = float(p["beta"]), float(e.manifest["cB"]), float(e.manifest["cPi"])
        n = len(e.games)
        m = [beta * (b / c_B) + (1.0 - beta) * (pi / c_Pi) for b, pi in zip(e.b, e.pi, strict=True)]
        infos = [GameInfo(g["tags"], g["developer"], g["publisher"]) for g in e.games]
        graph = build_graph_from_coplay(
            infos, e.coplay, weights=Weights(**p["weights"]), tags_per_game=int(p["tagsPerGame"])
        )
        return cls(
            params=p,
            games=e.games,
            M=RowMatrix(n, e.cols, m),
            B=RowMatrix(n, e.cols, e.b),
            Pi=RowMatrix(n, e.cols, e.pi),
            graph=graph,
            vectors=tfidf_vectors(dpp_features(e.games)),
            c_B=c_B,
            c_Pi=c_Pi,
        )


@dataclass(frozen=True)
class Filters:
    tags: tuple[str, ...] = ()
    max_price: float | None = None
    year_min: int | None = None
    year_max: int | None = None

    def passes(self, game: dict[str, Any]) -> bool:
        """Unknown price or year fails a filter on it (the demo's rule too)."""
        price, year = game.get("price"), game.get("year")
        if self.max_price is not None and (price is None or price > self.max_price):
            return False
        if (self.year_min is not None or self.year_max is not None) and year is None:
            return False
        if self.year_min is not None and year is not None and year < self.year_min:
            return False
        if self.year_max is not None and year is not None and year > self.year_max:
            return False
        own = set(game.get("tags") or [])
        return all(t in own for t in self.tags)

    @property
    def active(self) -> bool:
        return bool(self.tags) or any(
            v is not None for v in (self.max_price, self.year_min, self.year_max)
        )


@dataclass(frozen=True)
class Explanation:
    pick: int
    rank: int | None
    score: float
    contributions: list[Contribution]
    counterfactual: Counterfactual
    paths: list[GraphPath]
    kept_for_variety: bool


class ServedModel:
    """The model plus the catalogue lookups the endpoints need."""

    def __init__(
        self,
        model: Model | CatalogueModel,
        *,
        hashes: dict[str, str],
        data_version: str,
        reviews: ReviewIndex | None = None,
        terms: dict[int, list[str]] | None = None,
        games_index: GameIndex | None = None,
        descriptions: list[str] | None = None,
    ) -> None:
        self.model = model
        self.version = (
            CATALOGUE_MODEL_VERSION if isinstance(model, CatalogueModel) else MODEL_VERSION
        )
        self.games_index = games_index
        self.descriptions = descriptions or []
        self.reviews = reviews
        self.terms = terms or {}
        self.p = model.params
        self.ids = model.game_ids
        self.index = {gid: i for i, gid in enumerate(self.ids)}
        self.hashes = hashes
        self.data_version = data_version
        conf = self.p["confidence"]
        self.weight = float(confidence(np.array([0.0]), conf["alpha"], conf["eps"])[0])

    @classmethod
    def load(
        cls, slice_path: Path, params_path: Path, reviews_path: Path | None = None
    ) -> ServedModel:
        """Build the model; with a review export, also the review index (about 20 s for 6,000)."""
        raw = slice_path.read_bytes()
        slice_ = json.loads(raw)
        params = load_params(params_path)
        model = build_model(slice_, model_params(params))
        hashes = {
            slice_path.name: hashlib.sha256(raw).hexdigest(),
            params_path.name: hashlib.sha256(params_path.read_bytes()).hexdigest(),
        }
        t1 = slice_.get("split", {}).get("t1", "?")
        data_version = f"demo-slice v{slice_.get('version', '?')}, train split to {t1}"
        if reviews_path is None:
            return cls(model, hashes=hashes, data_version=data_version)
        raw_reviews = reviews_path.read_bytes()
        hashes[reviews_path.name] = hashlib.sha256(raw_reviews).hexdigest()
        games = json.loads(raw_reviews)["games"]
        index = build_reviews(games, model.game_ids, params["rag"], seed=int(params["seed"]))
        where = {gid: i for i, gid in enumerate(model.game_ids)}
        terms = {
            where[int(k)]: [str(t) for t, _ in g.get("terms", [])]
            for k, g in games.items()
            if int(k) in where
        }
        return cls(model, hashes=hashes, data_version=data_version, reviews=index, terms=terms)

    @classmethod
    def load_catalogue(
        cls, directory: Path, params_path: Path, reviews_path: Path | None = None
    ) -> ServedModel:
        """Serve the catalogue built offline (ADR-0022), with its ask index (ADR-0023)."""
        exported = read_catalogue(directory)
        model = CatalogueModel.from_export(exported)
        params = load_params(params_path)
        lsa = params["rag"]["lsa"]
        bm = params["rag"]["bm25"]
        if (directory / "ask.json").exists():
            # The LSA space shipped with the catalogue: the browser retrieves with the same one.
            dense = decode_dense(
                json.loads((directory / "ask.json").read_text(encoding="utf-8")),
                (directory / "ask.bin").read_bytes(),
            )
            index = build_with_dense(
                exported.games, exported.descriptions, dense, k1=float(bm["k1"]), b=float(bm["b"])
            )
        else:
            index = build_games_index(
                exported.games,
                exported.descriptions,
                dim=int(lsa["dim"]),
                min_df=int(lsa["min_df"]),
                k1=float(bm["k1"]),
                b=float(bm["b"]),
                seed=int(params["seed"]),
            )
        manifest_bytes = (directory / "catalogue.json").read_bytes()
        hashes = {
            "catalogue.json": hashlib.sha256(manifest_bytes).hexdigest(),
            params_path.name: hashlib.sha256(params_path.read_bytes()).hexdigest(),
        }
        t1 = exported.manifest.get("split", {}).get("t1", "?")
        n = len(exported.games)
        data_version = (
            f"catalogue v{exported.manifest.get('version', '?')}, {n} games, train split to {t1}"
        )
        reviews = terms = None
        if reviews_path is not None and reviews_path.exists():
            raw_reviews = reviews_path.read_bytes()
            hashes[reviews_path.name] = hashlib.sha256(raw_reviews).hexdigest()
            evidence = json.loads(raw_reviews)["games"]
            ids = model.game_ids
            reviews = build_reviews(evidence, ids, params["rag"], seed=int(params["seed"]))
            where = {gid: i for i, gid in enumerate(ids)}
            terms = {
                where[int(k)]: [str(t) for t, _ in g.get("terms", [])]
                for k, g in evidence.items()
                if int(k) in where
            }
        return cls(
            model,
            hashes=hashes,
            data_version=data_version,
            reviews=reviews,
            terms=terms,
            games_index=index,
            descriptions=exported.descriptions,
        )

    def aspects(self, pick: int, source: int, limit: int = 4) -> list[str]:
        """What the pick shares with a liked game: common tags (the pick's order), then the words
        both games' players use (06_RAG step 2)."""
        theirs = set(self.games[source].get("tags") or [])
        shared = [t for t in self.games[pick].get("tags") or [] if t in theirs]
        words = set(self.terms.get(source, []))
        shared += [w for w in self.terms.get(pick, []) if w in words and w not in shared]
        return shared[:limit]

    @property
    def games(self) -> list[dict[str, Any]]:
        return self.model.games

    def title(self, i: int) -> str:
        return str(self.games[i]["title"])

    def history(self, game_ids: list[int]) -> tuple[list[tuple[int, float]], list[int]]:
        """(index, weight) for known IDs in order, duplicates dropped; and the unknown IDs."""
        seen: set[int] = set()
        known, unknown = [], []
        for gid in game_ids:
            i = self.index.get(gid)
            if i is None:
                unknown.append(gid)
            elif i not in seen:
                seen.add(i)
                known.append((i, self.weight))
        return known, unknown

    def run(
        self, history: list[tuple[int, float]], *, k: int, filters: Filters, diversity: bool
    ) -> Recommendation:
        """The pipeline; without diversity the picks are the relevance-only top k (no DPP)."""
        allowed = [filters.passes(g) for g in self.games] if filters.active else None
        rec = recommend(
            history,
            self.model.M,
            vectors=self.model.vectors,
            game_ids=self.ids,
            k=k,
            n_candidates=int(self.p["candidates"]),
            theta=float(self.p["theta"]),
            allowed=allowed,
        )
        if diversity:
            return rec
        return Recommendation(
            scores=rec.scores,
            candidates=rec.candidates,
            relevance_top=rec.relevance_top,
            picks=list(rec.relevance_top),
            variety=[False] * len(rec.relevance_top),
            steps=[],
        )

    def contributions(self, history: list[tuple[int, float]], pick: int) -> list[Contribution]:
        return attributions(
            history,
            pick,
            self.model.M,
            self.model.B,
            self.model.Pi,
            beta=float(self.p["beta"]),
            c_B=self.model.c_B,
            c_Pi=self.model.c_Pi,
            game_ids=self.ids,
        )

    def explain(
        self, history: list[tuple[int, float]], pick: int, *, filters: Filters
    ) -> Explanation:
        rec = self.run(history, k=int(self.p["k"]), filters=filters, diversity=True)

        def pipeline(h: list[tuple[int, float]]) -> list[int]:
            return self.run(h, k=int(self.p["k"]), filters=filters, diversity=True).picks

        parts = self.contributions(history, pick)
        rank = rec.picks.index(pick) if pick in rec.picks else None
        cf = (
            greedy(pipeline, history, pick, [c.game for c in parts])
            if rank is not None
            else Counterfactual(pick, [], 0, [])
        )
        return Explanation(
            pick=pick,
            rank=rank,
            score=float(rec.scores[pick]),
            contributions=parts,
            counterfactual=cf,
            paths=related_by(self.model.graph, parts[0].game, pick) if parts else [],
            kept_for_variety=bool(rank is not None and rec.variety[rank]),
        )

    def search(self, q: str, limit: int = 10) -> list[int]:
        """Titles starting with q, then containing it; ties to the most reviewed, then by ID."""
        want = q.strip().lower()
        if not want:
            return []
        scored = []
        for i, g in enumerate(self.games):
            title = str(g["title"]).lower()
            at = title.find(want)
            if at >= 0:
                scored.append((0 if at == 0 else 1, -int(g.get("plays") or 0), self.ids[i], i))
        return [i for *_, i in sorted(scored)[:limit]]

    def node_label(self, node: int | None) -> str:
        return "" if node is None else self.model.graph.names[node]

    def ask(
        self,
        question: str,
        history: list[tuple[int, float]],
        *,
        k: int,
        filters: Filters,
        wording: Wording | None = None,
    ) -> list[Asked]:
        """The ask box (ADR-0023): retrieve games for the question, fuse with the taste of
        `history` (with popularity, play counts in the training window, when it is empty), and
        write one grounded sentence per pick."""
        if self.games_index is None:
            raise LookupError("the ask box needs the served catalogue")
        allowed = (
            np.array([filters.passes(g) for g in self.games], dtype=bool)
            if filters.active
            else None
        )
        hits = {h.game: h for h in self.games_index.search(question, 200, allowed=allowed)}
        owned = {j for j, _ in history}
        scores = score_history(history, self.model.M) if history else None
        prior = scores if scores is not None else self.popularity()
        ranked = with_taste(list(hits.values()), prior, owned)[:k]
        out: list[Asked] = []
        facts: list[PickFacts] = []
        for pick, _ in ranked:
            parts = self.contributions(history, pick) if history else []
            total = float(scores[pick]) if scores is not None else 0.0
            reasons = shares([(self.title(c.game), c.total) for c in parts], total)
            new = bool(self.games[pick].get("new"))
            facts.append(PickFacts(pick, self.title(pick), hits[pick].matches, reasons, new))
            out.append(Asked(pick, hits[pick], parts, total, "", "template"))
        titles = [str(g["title"]) for g in self.games]
        for i, (sentence, how, _) in enumerate(answer(question, facts, titles, wording)):
            out[i] = Asked(out[i].pick, out[i].hit, out[i].parts, out[i].score, sentence, how)
        return out

    def popularity(self) -> np.ndarray:
        """Each game's plays in the training window: the order a question alone is fused with."""
        return np.array([float(g.get("plays") or 0) for g in self.games], dtype=np.float64)

    def description(self, i: int, words: int = 25) -> str | None:
        """A game's short store description, at most `words` words (NFR-07's limit on quotes)."""
        text = self.descriptions[i] if i < len(self.descriptions) else ""
        cut = text.split()
        if not cut:
            return None
        return " ".join(cut[:words]) + ("…" if len(cut) > words else "")


@dataclass(frozen=True)
class Asked:
    pick: int
    hit: Hit
    parts: list[Contribution]
    score: float
    sentence: str
    written_by: str

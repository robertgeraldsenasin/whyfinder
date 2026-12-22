"""Natural-language queries for the API (FR-18, FR-23): the Python twin of web/src/lib/query.ts.

Clauses are separated by commas, semicolons, "and" or "with" (a title containing one stays whole):
"like X", "similar to X" or a bare exact title become anchors; any tag of the catalogue (and a few
synonyms) becomes a tag filter; "under $20", "free", "after 2012", "since 2012", "before 2010",
"until 2010", "2010 to 2014", "from 2010 to 2014", "2010s" and a bare year set price and year. A
clause that says nothing as a whole is read as a run of such pieces ("like portal 2 under $20",
"portal 2 co-op"), with filler words such as "or" and "but" between them. Everything else is
returned as unresolved.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from whyfinder.serve.titles import title_index

SYNONYMS = {
    "coop": "Co-op",
    "cooperative": "Co-op",
    "singleplayer": "Singleplayer",
    "solo": "Singleplayer",
    "multiplayer": "Multiplayer",
    "scifi": "Sci-fi",
    "sciencefiction": "Sci-fi",
    "roguelite": "Rogue-lite",
    "roguelike": "Rogue-like",
    "shooter": "Shooter",
    "fps": "FPS",
    "rpg": "RPG",
}
PRICE = re.compile(
    r"^(?:under|below|less than|cheaper than|max|up to|<)"
    r"\s*\$?\s*(\d+(?:\.\d+)?)\s*(?:dollars|usd)?$"
)
AFTER = re.compile(r"^(after|since|from)\s+((?:19|20)\d\d)$")
BEFORE = re.compile(r"^(before|until|up to|through)\s+((?:19|20)\d\d)$")
RANGE = re.compile(r"^(?:from\s+)?((?:19|20)\d\d)\s*(?:-|to|–|—)\s*((?:19|20)\d\d)$")
DECADE = re.compile(r"^((?:19|20)\d)0s$")
LIKE = re.compile(r"^(?:games?\s+)?(?:like|similar to)\s+(.+)$")
SPLIT = re.compile(r"(,|;|\band\b|\bwith\b)", re.IGNORECASE)


@dataclass
class Parsed:
    anchors: list[int] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    max_price: float | None = None
    year_min: int | None = None
    year_max: int | None = None
    unresolved: list[str] = field(default_factory=list)


def fold(text: str) -> str:
    """Lower case, letters and digits only: "Co-op" and "co op" both become "coop"."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return re.sub(r"[^a-z0-9]+", "", "".join(c for c in decomposed if not unicodedata.combining(c)))


def find_game(phrase: str, games: Sequence[dict[str, Any]]) -> int | None:
    """The game a phrase names well: its words, its start, its initials ("rdr2"); None if none."""
    return title_index(games).find(phrase)


def _is_title(phrase: str, games: Sequence[dict[str, Any]]) -> bool:
    c = phrase.strip().lower()
    m = LIKE.match(c)
    return title_index(games).exact(m.group(1) if m else c) is not None


def clauses(text: str, games: Sequence[dict[str, Any]]) -> list[str]:
    parts = SPLIT.split(text)
    out: list[str] = []
    i = 0
    while i < len(parts):
        for j in range(min(len(parts) - 1, i + 4), i, -2):
            joined = "".join(parts[i : j + 1])
            if _is_title(joined, games):
                out.append(joined.strip())
                i = j + 2
                break
        else:
            if parts[i].strip():
                out.append(parts[i].strip())
            i += 2
    return out


@dataclass(frozen=True)
class Piece:
    """What one clause can say: a game to start from, a tag, a price cap or a span of years."""

    kind: str  # "anchor", "tag", "price" or "years"
    index: int = -1
    tag: str = ""
    price: float = 0.0
    year_min: int | None = None
    year_max: int | None = None


#: Words a description can carry between its pieces without meaning anything to the parser.
FILLER = frozenset({"or", "but", "plus", "also", "games", "game", "something", "anything", "some"})
#: The longest piece tried inside a clause, in words ("like" and a long title).
MAX_PIECE_WORDS = 10


def read_clause(
    c: str, games: Sequence[dict[str, Any]], vocabulary: dict[str, str]
) -> Piece | None:
    """What a whole clause (lower case, single spaces) says, or None."""
    if m := LIKE.match(c):
        i = find_game(m.group(1), games)
        return None if i is None else Piece("anchor", index=i)
    if c in ("free", "free to play", "f2p"):
        return Piece("price", price=0.0)
    if m := PRICE.match(c):
        return Piece("price", price=float(m.group(1)))
    if m := AFTER.match(c):
        return Piece("years", year_min=int(m.group(2)) + (1 if m.group(1) == "after" else 0))
    if m := BEFORE.match(c):
        return Piece("years", year_max=int(m.group(2)) - (1 if m.group(1) == "before" else 0))
    if m := RANGE.match(c):
        a, b = int(m.group(1)), int(m.group(2))
        return Piece("years", year_min=min(a, b), year_max=max(a, b))
    if m := DECADE.match(c):
        start = int(m.group(1) + "0")
        return Piece("years", year_min=start, year_max=start + 9)
    if re.fullmatch(r"(?:19|20)\d\d", c):
        return Piece("years", year_min=int(c), year_max=int(c))
    key = fold(c)
    tag = vocabulary.get(key)
    if tag is None and key in SYNONYMS and fold(SYNONYMS[key]) in vocabulary:
        tag = SYNONYMS[key]
    if tag is not None:
        return Piece("tag", tag=tag)
    i = title_index(games).exact(c)
    return None if i is None else Piece("anchor", index=i)


@dataclass(frozen=True)
class _Best:
    pieces: int
    game_words: int
    take: int
    piece: Piece | None


def read_pieces(c: str, read: Callable[[str], Piece | None]) -> list[Piece] | None:
    """A clause that says nothing as a whole, read as a run of pieces that each do: "like portal 2
    under $20", "co-op like portal 2 after 2015", "portal 2 co-op", "like portal 2 or terraria".
    Filler words may sit between pieces; any other word left over and the clause stays unresolved.
    The reading with the fewest pieces wins, then the one with the fewest words inside its games
    (so "or" is not swallowed into a title), then the longest first piece. A reading made only of
    tags ("roguelike horror") stays as words, for the ask box to weigh rather than require; commas
    ("roguelike, horror") still make them filters."""
    words = [w for w in c.split(" ") if w]
    n = len(words)
    if n < 2:
        return None
    best: list[_Best | None] = [None] * (n + 1)
    best[n] = _Best(0, 0, 0, None)
    for i in range(n - 1, -1, -1):
        here: _Best | None = None
        after = best[i + 1]
        if words[i] in FILLER and after is not None:
            here = _Best(after.pieces, after.game_words, 1, None)
        for length in range(min(MAX_PIECE_WORDS, n - i), 0, -1):
            rest = best[i + length]
            if rest is None:
                continue
            piece = read(" ".join(words[i : i + length]))
            if piece is None:
                continue
            pieces = rest.pieces + 1
            game_words = rest.game_words + (length if piece.kind == "anchor" else 0)
            if (
                here is None
                or pieces < here.pieces
                or (pieces == here.pieces and game_words < here.game_words)
            ):
                here = _Best(pieces, game_words, length, piece)
        best[i] = here
    first = best[0]
    if first is None or first.pieces == 0:
        return None
    out: list[Piece] = []
    i = 0
    while i < n:
        b = best[i]
        assert b is not None
        if b.piece is not None:
            out.append(b.piece)
        i += b.take
    return None if all(p.kind == "tag" for p in out) else out


def parse_query(text: str, games: Sequence[dict[str, Any]]) -> Parsed:
    vocabulary = {fold(t): t for g in games for t in (g.get("tags") or [])}
    out = Parsed()
    seen: dict[str, Piece | None] = {}

    def read(piece: str) -> Piece | None:
        if piece not in seen:
            seen[piece] = read_clause(piece, games, vocabulary)
        return seen[piece]

    for raw in clauses(text, games):
        c = re.sub(r"\s+", " ", raw.lower())
        whole = read(c)
        pieces = [whole] if whole is not None else read_pieces(c, read)
        if pieces is None:
            out.unresolved.append(raw)
            continue
        for p in pieces:
            if p.kind == "anchor":
                if p.index not in out.anchors:
                    out.anchors.append(p.index)
            elif p.kind == "tag":
                if p.tag not in out.tags:
                    out.tags.append(p.tag)
            elif p.kind == "price":
                out.max_price = p.price
            else:
                if p.year_min is not None:
                    out.year_min = p.year_min
                if p.year_max is not None:
                    out.year_max = p.year_max
    return out

"""Finding a game by what people type (ADR-0025): the Python twin of web/src/lib/search.ts.

Titles and queries are read the same way: case, accents in U+0300 to U+036F, the trademark signs
and apostrophes go; other punctuation splits words; roman numerals up to XX read as numbers.
Matches come in tiers: the same words (0); the title's start (1), every query word starting a title
word in any order (2), or the title's initials (3), which are equally good, so the more played game
wins among them; one typo in a word of four letters or more (4). Ties go to plays, then the shorter
title (in UTF-16 code units, as JavaScript counts), then the index. One typed character is not a
search.
"""

from __future__ import annotations

import re
import unicodedata
from collections import OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

_NUMERALS = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"]
_NUMERALS += ["x" + r for r in _NUMERALS[:9]] + ["xx"]
_ROMAN = {r: str(k + 1) for k, r in enumerate(_NUMERALS)}
_MARKS = re.compile("[\u0300-\u036f]")
_SIGNS = re.compile("[\u2122\u00ae\u00a9]")
_QUOTES = re.compile("['\u2019`]")
_SPLIT = re.compile(r"[^a-z0-9]+")
_DIGITS = re.compile(r"^\d+$")


def plain_words(text: str) -> list[str]:
    """The words of a title or a query before numerals are read."""
    t = unicodedata.normalize("NFKD", text.lower())
    t = _QUOTES.sub("", _SIGNS.sub("", _MARKS.sub("", t)))
    return [w for w in _SPLIT.split(t) if w]


def title_words(text: str) -> list[str]:
    """The words of a title or a query, as both are compared."""
    return [_ROMAN.get(w, w) for w in plain_words(text)]


def long_enough(text: str) -> bool:
    """Two characters typed at least: "x" alone is not a search, though it reads as 10."""
    return len("".join(plain_words(text))) >= 2


def _initials(words: Sequence[str]) -> str:
    return "".join(w if _DIGITS.match(w) else w[0] for w in words)


def within_one(a: str, b: str) -> bool:
    """At most one edit (insert, delete, substitute or swap two neighbours) between a and b."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    i = 0
    while i < la and i < lb and a[i] == b[i]:
        i += 1
    if la == lb:
        if a[i + 1 :] == b[i + 1 :]:
            return True
        return i + 1 < la and a[i] == b[i + 1] and a[i + 1] == b[i] and a[i + 2 :] == b[i + 2 :]
    return a[i + 1 :] == b[i:] if la > lb else a[i:] == b[i + 1 :]


@dataclass(frozen=True)
class _Entry:
    words: tuple[str, ...]
    joined: str
    initials: tuple[str, ...]


def _js_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


class TitleIndex:
    def __init__(self, games: Sequence[dict[str, Any]]) -> None:
        self.games = games
        entries = []
        for g in games:
            plain = plain_words(str(g["title"]))
            words = [_ROMAN.get(w, w) for w in plain]
            forms: list[str] = []
            for ws in (words, plain):
                for form in (
                    _initials(ws),
                    _initials(ws[1:]) if ws[:1] == ["the"] and len(ws) > 1 else "",
                ):
                    if form and form not in forms:
                        forms.append(form)
            entries.append(_Entry(tuple(words), " ".join(words), tuple(forms)))
        self.entries = entries
        # A title's words -> its most played game (the first on a tie), for exact lookups.
        self.by_words: dict[str, int] = {}
        for i, e in enumerate(entries):
            held = self.by_words.get(e.joined)
            if held is None or (games[i].get("plays") or 0) > (games[held].get("plays") or 0):
                self.by_words[e.joined] = i

    def tier(self, i: int, query: Sequence[str]) -> int | None:
        """How well game i answers a query: 0 (best) to 4, or None."""
        if not query:
            return None
        e = self.entries[i]
        q = " ".join(query)
        if e.joined == q:
            return 0
        if e.joined.startswith(q):
            return 1

        def each(fits: Callable[[str, str], bool]) -> bool:
            used: set[int] = set()
            for w in query:
                k = next(
                    (j for j, word in enumerate(e.words) if j not in used and fits(w, word)), -1
                )
                if k < 0:
                    return False
                used.add(k)
            return True

        if each(lambda w, word: word.startswith(w)):
            return 2
        squashed = "".join(query)
        if len(squashed) >= 2 and any(
            x.startswith(squashed) and (len(squashed) >= 3 or len(x) == len(squashed))
            for x in e.initials
        ):
            return 3
        if any(len(w) >= 4 for w in query) and each(
            lambda w, word: (
                word.startswith(w)
                or (len(w) >= 4 and (within_one(w, word) or within_one(w, word[: len(w)])))
            )
        ):
            return 4
        return None

    def _weight(self, i: int) -> float:
        g = self.games[i]
        return float(g.get("plays") or 0) or float(g.get("reviews") or 0) / 20

    def search(self, text: str, limit: int = 6, skip: frozenset[int] = frozenset()) -> list[int]:
        """The best `limit` games for a query, skipping `skip`."""
        if not long_enough(text):
            return []
        query = title_words(text)
        hits = []
        for i in range(len(self.games)):
            if i in skip:
                continue
            t = self.tier(i, query)
            if t is not None:
                band = 0 if t == 0 else 1 if t <= 3 else 2
                hits.append((band, -self._weight(i), _js_length(str(self.games[i]["title"])), i))
        return [i for *_, i in sorted(hits)[:limit]]

    def find(self, text: str) -> int | None:
        """The game a phrase names, if it names one well (tiers 0 to 3), else None."""
        if not long_enough(text):
            return None
        best = self.search(text, 1)
        if not best:
            return None
        t = self.tier(best[0], title_words(text))
        return best[0] if t is not None and t <= 3 else None

    def exact(self, text: str) -> int | None:
        """Is the phrase exactly a title, by its words? The most played such game."""
        if not long_enough(text):
            return None
        return self.by_words.get(" ".join(title_words(text)))


_INDEXES: OrderedDict[int, tuple[Sequence[dict[str, Any]], TitleIndex]] = OrderedDict()


def title_index(games: Sequence[dict[str, Any]]) -> TitleIndex:
    """One index per list of games, built on first use; the last four lists are kept."""
    key = id(games)
    held = _INDEXES.get(key)
    if held is not None and held[0] is games:
        _INDEXES.move_to_end(key)
        return held[1]
    index = TitleIndex(games)
    _INDEXES[key] = (games, index)
    while len(_INDEXES) > 4:
        _INDEXES.popitem(last=False)
    return index

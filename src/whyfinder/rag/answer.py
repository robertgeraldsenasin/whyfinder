"""Answers for the ask box (ADR-0023): one sentence per pick, grounded in what was retrieved.

The template writes every sentence from the pick's facts: the words of the question it matched and
where, the share of its score each of your games gave (FR-10, exact), and whether it is newer than
the play data. A language model may reword the drafts (opt-in, any OpenAI-compatible endpoint), but
every sentence it returns is checked against the same facts and replaced by the draft when it:

- runs past 60 words or does not name its game;
- names a catalogue game that is neither the pick nor one of the games behind it;
- states a percentage that is not one of the pick's shares;
- quotes a word that the pick did not match.

The network is injected (`Wording`), so tests never reach a model.
"""

from __future__ import annotations

import json
import re
import urllib.request
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from whyfinder.rag.claims import MAX_WORDS, PERCENT, names, unlisted_games
from whyfinder.rag.games import FIELDS, Match

Wording = Callable[[str], str]
# Double quotes only, straight or curly: an apostrophe ("Assassin's") is not a quote.
QUOTED = re.compile('["\u201c\u201d]([^"\u201c\u201d]{1,40})["\u201c\u201d]')
FIELD_NAMES = {
    "title": "title",
    "tags": "tags",
    "genres": "genres",
    "studios": "studio",
    "description": "description",
}


@dataclass(frozen=True)
class PickFacts:
    """What may be said about one pick."""

    game: int
    title: str
    matches: tuple[Match, ...]
    reasons: tuple[
        tuple[str, int], ...
    ]  # (one of your games, % of the pick's score), largest first
    new: bool


def shares(contributions: Sequence[tuple[str, float]], score: float) -> tuple[tuple[str, int], ...]:
    """Positive contributions as whole percentages of the score, largest first (at most two)."""
    if score <= 0.0:
        return ()
    out = [(t, round(100.0 * c / score)) for t, c in contributions if c > 0.0]
    return tuple((t, p) for t, p in out if p >= 1)[:2]


def _join(items: Sequence[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def template(f: PickFacts) -> str:
    """The grounded draft for one pick."""
    if f.matches:
        terms = _join([f"“{m.term}”" for m in f.matches[:4]])
        where = [FIELD_NAMES[x] for x in FIELDS if any(x in m.fields for m in f.matches[:4])]
        first = f"{f.title} matches {terms} in its {_join(where)}"
    else:
        first = f"{f.title} is close in meaning to what you asked for"
    if f.reasons:
        parts = [f"{p}% of its score comes from {t}" for t, p in f.reasons]
        return f"{first}, and {_join(parts)}."
    if f.new:
        tail = "it is newer than the play data, so it reached you through its tags and studios"
        return f"{first}; {tail}."
    return f"{first}."


def problems(text: str, f: PickFacts, catalogue: Iterable[str]) -> list[str]:
    """Why a reworded sentence may not stand (empty when it may)."""
    out = []
    if len(text.split()) > MAX_WORDS:
        out.append(f"longer than {MAX_WORDS} words")
    if not names(text, f.title):
        out.append("does not name its game")
    allowed = {f.title, *(t for t, _ in f.reasons)}
    extra = unlisted_games(text, [], catalogue, allowed)
    if extra:
        out.append(f"names {', '.join(extra)}")
    known = {float(p) for _, p in f.reasons}
    out.extend(
        f"states {v}%, not one of its shares"
        for v in PERCENT.findall(text)
        if float(v) not in known
    )
    terms = {m.term for m in f.matches}
    out.extend(
        f"quotes “{q}”, which it did not match"
        for q in QUOTED.findall(text)
        if q.strip().lower() not in terms and q not in allowed
    )
    return out


PROMPT = """You reword short explanations of game recommendations. For each pick below, rewrite its
draft as one natural sentence of at most 40 words. Use only the facts given: name the pick, keep
every percentage exactly as written, mention no other game than the ones in its facts, and quote no
word it did not match. Answer with JSON only: {{"sentences": ["...", ...]}}, one per pick, in order.

Question: {question}
Picks:
{picks}"""


def prompt(question: str, facts: Sequence[PickFacts], drafts: Sequence[str]) -> str:
    picks = [
        {
            "title": f.title,
            "matched_words": [m.term for m in f.matches],
            "score_shares_from_your_games": [{"game": t, "percent": p} for t, p in f.reasons],
            "newer_than_play_data": f.new,
            "draft": d,
        }
        for f, d in zip(facts, drafts, strict=True)
    ]
    return PROMPT.format(question=question, picks=json.dumps(picks, ensure_ascii=False, indent=1))


def answer(
    question: str,
    facts: Sequence[PickFacts],
    catalogue: Sequence[str],
    wording: Wording | None = None,
) -> list[tuple[str, str, list[str]]]:
    """(sentence, "model" or "template", the problems that sent a model sentence back) per pick."""
    drafts = [template(f) for f in facts]
    if wording is None or not facts:
        return [(d, "template", []) for d in drafts]
    try:
        raw = json.loads(_json_part(wording(prompt(question, facts, drafts))))
        sentences = raw["sentences"]
        if not isinstance(sentences, list) or len(sentences) != len(facts):
            raise ValueError("wrong number of sentences")
    except (ValueError, KeyError, TypeError, OSError) as error:
        return [(d, "template", [f"model answer unusable: {error}"]) for d in drafts]
    out = []
    for f, d, s in zip(facts, drafts, sentences, strict=True):
        text = " ".join(str(s).split())
        issues = problems(text, f, catalogue)
        out.append((d, "template", issues) if issues else (text, "model", []))
    return out


def _json_part(text: str) -> str:
    """The JSON object in a reply, without code fences or chatter around it."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    return text[start : end + 1]


def openai_compatible(
    url: str,
    key: str,
    model: str,
    *,
    timeout: float = 20.0,
    opener: Callable[..., object] = urllib.request.urlopen,
) -> Wording:
    """A `Wording` for any OpenAI-compatible chat endpoint (OpenAI, Groq, OpenRouter, a Hugging Face
    router, a local server ...)."""
    if not url.startswith("https://") and not url.startswith("http://localhost"):
        raise ValueError("the model endpoint must use HTTPS")

    def call(text: str) -> str:
        body = json.dumps(
            {
                "model": model,
                "temperature": 0,
                "messages": [{"role": "user", "content": text}],
            }
        ).encode()
        request = urllib.request.Request(  # noqa: S310
            url,
            data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        )
        with opener(request, timeout=timeout) as response:  # type: ignore[attr-defined]
            reply = json.loads(response.read())
        return str(reply["choices"][0]["message"]["content"])

    return call

"""Grounded answers for the ask box and the checks on a model's rewording (ADR-0023)."""

from __future__ import annotations

import io
import json
from typing import Any

import pytest

from whyfinder.rag.answer import PickFacts, answer, openai_compatible, problems, shares, template
from whyfinder.rag.games import Match

CATALOGUE = ["Stardew Valley", "Terraria", "Hades", "Farm Together", "Portal"]
STARDEW = PickFacts(
    game=0,
    title="Stardew Valley",
    matches=(Match("cozy", ("tags",)), Match("farming", ("tags", "description"))),
    reasons=(("Terraria", 62), ("Farm Together", 20)),
    new=False,
)
NEW = PickFacts(
    game=9, title="Hades", matches=(Match("roguelike", ("tags",)),), reasons=(), new=True
)


def test_shares_are_whole_percentages_of_the_score_largest_first() -> None:
    assert shares([("A", 3.0), ("B", 1.0), ("C", -0.5)], 4.0) == (("A", 75), ("B", 25))
    assert shares([("A", 1.0)], 0.0) == ()
    assert shares([("A", 0.001), ("B", 3.0)], 3.0) == (("B", 100),)


def test_the_template_says_only_the_facts() -> None:
    text = template(STARDEW)
    assert text == (
        "Stardew Valley matches “cozy” and “farming” in its tags and description, and 62% of its "
        "score comes from Terraria and 20% of its score comes from Farm Together."
    )
    assert problems(text, STARDEW, CATALOGUE) == []
    assert "newer than the play data" in template(NEW)
    bare = PickFacts(game=1, title="Portal", matches=(), reasons=(), new=False)
    assert template(bare) == "Portal is close in meaning to what you asked for."


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("Stardew Valley is like Hades.", "names Hades"),
        ("Stardew Valley owes 70% to Terraria.", "states 70%"),
        ("A cozy farm.", "does not name its game"),
        ("Stardew Valley is “relaxing”, like Terraria.", "quotes “relaxing”"),
        ("Stardew Valley " + "word " * 70, "longer than 60 words"),
    ],
)
def test_a_reworded_sentence_must_keep_to_the_facts(text: str, problem: str) -> None:
    assert any(problem in p for p in problems(text, STARDEW, CATALOGUE))


def test_model_sentences_that_fail_fall_back_to_the_template() -> None:
    good = "Stardew Valley is a cozy farming game; 62% of its score comes from Terraria."
    bad = "Hades is like Portal."
    reply = json.dumps({"sentences": [good, bad]})
    out = answer("cozy farming", [STARDEW, NEW], CATALOGUE, wording=lambda _: f"Sure!\n{reply}")
    assert out[0] == (good, "model", [])
    assert out[1][0] == template(NEW)
    assert out[1][1] == "template"
    assert any("Portal" in p for p in out[1][2])


def test_an_unusable_reply_keeps_every_draft() -> None:
    for reply in ("no json here", '{"sentences": ["only one"]}', '{"other": 1}'):
        out = answer("q", [STARDEW, NEW], CATALOGUE, wording=lambda _, r=reply: r)
        assert [s for s, *_ in out] == [template(STARDEW), template(NEW)]
        assert all(how == "template" for _, how, _ in out)
    assert answer("q", [STARDEW], CATALOGUE) == [(template(STARDEW), "template", [])]


def test_the_endpoint_call_sends_a_bearer_token_and_reads_the_reply() -> None:
    seen: dict[str, Any] = {}

    def opener(request: Any, timeout: float) -> io.BytesIO:
        seen["url"] = request.full_url
        seen["auth"] = request.get_header("Authorization")
        seen["body"] = json.loads(request.data)
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": "hi"}}]}).encode())

    call = openai_compatible("https://llm.example/v1/chat/completions", "k", "m", opener=opener)
    assert call("prompt") == "hi"
    assert seen["auth"] == "Bearer k"
    assert seen["body"]["model"] == "m"
    assert seen["body"]["messages"][0]["content"] == "prompt"
    with pytest.raises(ValueError, match="HTTPS"):
        openai_compatible("http://llm.example", "k", "m")

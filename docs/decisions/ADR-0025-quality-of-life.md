# ADR-0025: Quality of life: memory, sharing, forgiving search, feedback on picks

- **Status:** Accepted
- **Date:** 2026-12-20
- **Deciders:** Robert Gerald Senasin
- **Issue:** #122

## Context

A walk through the demo against what game recommendation sites offer found that it explained its
picks better than most, but was harder to live with:

- **Nothing was remembered:** a reload lost your sky, hours and filters.
- **A sky could not be shared,** which a pitch needs most.
- **Title search was a substring match on the raw title.** "dark souls 3", "gta v", "counter
  strike", "baldurs gate 3", "half life 2", "civ 6", "hades 2" and "nier automata" found nothing,
  because of ™, apostrophes, hyphens, roman numerals and abbreviations.
- **There was no way to react to a pick:** keep it, rule it out, say you had played it, or ask for
  more.
- **Filters could only be typed.**
- **The catalogue's Steam review share was never shown.**
- **Changing your sky hid the whole hand until you dealt again.**
- **Nothing could be undone.**

## Decision

**Memory.** This browser keeps your sky (with hours), the filters, the games you hid and the games
you saved, in `localStorage` under `whyfinder.sky.v1`.

- Games are stored by Steam ID, not by index, so a new catalogue keeps a memory valid and drops what
  it no longer serves.
- Memory is read before it is first written, so a slow start cannot wipe it.
- Anything malformed is cleaned field by field, never thrown.
- A returning visitor gets their hand at once, dealt quietly (no show).

**Share links.** `?sky=620.30,400.12` (Steam ID.hours, at most twelve) plus `tag=` (repeated),
`max=`, `from=` and `to=`.

- On a phone the share sheet opens; elsewhere the link is copied.
- Opening a link replaces the sky in view, and the address loses its parameters, so a reload uses
  memory.
- The note says how many games the catalogue lacks, and "Back to mine" restores the visitor's own sky.

**Forgiving title search** (`lib/search.ts`, used by the box and by descriptions). Titles and queries
are read the same way:

- Case, accents, ™ ® © and apostrophes are dropped.
- Other punctuation splits words.
- Roman numerals up to XX read as numbers, from a Map, so a word like "constructor" is not looked up
  on Object's prototype.

Matches come in tiers, best first:

- the same words;
- the title's start, every word starting a title word in any order, or the title's initials ("gta v",
  "gtav", "rdr2", "bg3", "l4d2"; two letters only when they are all the initials). These are equally
  good, so among them the more played game wins;
- one typo in a word of four letters or more.

Ties go to plays, then the shorter title, then the index. A single letter is not a search. On the
13,138-game catalogue a search takes 4 to 30 ms on a laptop.

**Feedback on picks**, in the pick's detail:

- **Save for later** keeps the game on a list in Your sky, with a link to Steam.
- **Not for me** hides it from every later hand until "Deal again". Hidden games are removed through
  the pipeline's `allowed` mask, as filters are, so the hand is still ten picks. The re-deal is
  quiet.
- **I've played it** adds the game to your sky.
- **Deal another hand** passes on the ten shown for this visit, with the show; "Back to the first
  hand" clears that.

**Filters panel.** It sets the same filters a description does:

- price: Free, under $5, $10, $20, $40;
- release years: 2023, 2020, 2015 or 2010 or later, or before 2010;
- tags: the 24 most common, plus any already chosen.

A live count shows how many games pass. It is a native modal dialog, so focus is kept and Esc
closes it.

**Review labels.** The pick shows Steam's label with its share and count ("Very Positive · 83% of
210,551 reviews"), and each card shows "83% positive". The thresholds are community-documented, not
published by Valve, and have held for years:

- Overwhelmingly Positive: 95% and 500 reviews.
- Very Positive: 80% and 50 reviews.
- Positive: 80% and 10 reviews.
- Mostly Positive: 70%.
- Mixed: 40%.
- Mostly Negative: 20%.
- Negative, Very Negative and Overwhelmingly Negative below that, by the same counts.
- No label below ten reviews.

**An out-of-date hand stays.** Changing your sky marks the hand out of date ("Deal the new hand")
instead of hiding it.

**Undo.** A note at the foot of the screen says what happened and offers to undo it: removing a
game, starting over, hiding, saving, and opening a shared sky. It stays while hovered or focused.

**`/`** focuses the box, unless you are typing.

## Consequences

- A visitor's sky lives in one browser. Clearing site data clears it, and a share link is how it
  travels.
- Hidden games stay hidden in this browser until shown again from Your sky.
- Search is forgiving, so it can return near misses after the exact ones. Those are ranked last, and
  descriptions add a game only for the first three tiers.
- The review labels describe the dataset's counts, not today's store page.

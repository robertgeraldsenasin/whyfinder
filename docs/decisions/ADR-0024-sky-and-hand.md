# ADR-0024: Sky and hand, organised: art cards, a band of sky, a sheet, and a light theme

- **Status:** Accepted (amends the layout, components and colour sections of ADR-0018; its type,
  cards, suits, tiers, motion, sound and effects stay). Amended 2026-12-19 (#120): the deal has the
  stage again.
- **Date:** 2026-12-19
- **Deciders:** Robert Gerald Senasin
- **Issue:** #118

## Context

The demo now serves 13,138 games and answers questions, but on a phone it hid them. A tour on a
412 px screen found:

- The sky took the first screen. Then came the panel for adding games, then the hand as a list of
  titles, and the reasons for a pick another long scroll below. Tapping a card scrolled the page
  away from the sky that drew its reasons.
- No pick, starter hand or answer showed the game itself. People take in a picture far faster than a
  title, which is why discovery products lead with art.
- Two inputs (search, and "Or ask in your own words") looked like rivals.
- The page was dark only, although FR-22 asks for axe 0 violations "light and dark".
- On desktop the three columns held, but the hand was cramped titles and the pick panel a long read.

Gerald chose, among three directions: keep the sky, but as a short live band with the hand below as
art cards, tabs for the hand, the map and your sky, and a pick's detail sliding up over the list.
He chose light and dark themes that follow the device, and asked to keep the full show (the deal,
the impact frames, the sound) and the themed words (Ace of hearts, Your hand, Twin star).

What the research says, briefly:

- Explanations: users rate a short, one-sided reason ("because you love X") above a balanced
  breakdown at first sight; several explanation styles at once can overload, and the details are
  best one step away (progressive disclosure).
- Phones: a bottom sheet keeps context (a map above it) where a new page would lose it. It should be
  dismissible by Back, never stacked on another sheet, and not used for long flows. On wide screens
  the same content belongs in a side panel.
- Lists of options to compare scan better as a grid or list of cards than as a carousel.

## Decision

**One box.** One field adds a game or asks (FR-18, FR-23, FR-24). Typing shows matching games
with their art. The arrow keys and a tap add a game. Enter or **Ask** reads the text as before:
titles join your sky, tags, price and years become filters, and the rest is asked. The list never
takes Enter by itself, so "farming with friends" is asked, not swapped for "Farming Simulator".
Filters sit beside it as chips, with the primary action ("Find my next game", "Update my picks").

**The hand as art cards.** Each pick shows its Steam header image with the miniature card (rank and
suit) on its corner, its title, its closeness tier and one reason: the game that carried it most,
and the next if that one carried under 75% of the positive share ("Because you love Rust and Arma
3"). The exact shares, players' words, the counterfactual and the paths stay in the pick's detail.

**Stacked layouts** (narrower than 1,100 px, or shorter than 601 px): the box, then tabs (Your
hand, Star map, Your sky), sticky at the top, then a band of sky about a third of the screen high,
then the tab's content. Star map makes the band about two thirds of the screen. A tap on a card opens
the pick in a **sheet**:

- It stops below the band (at least 200 px and at most 74% of the screen), so the reason lines it draws stay in
  view, and the page is scrolled to its top while it is open.
- It is not modal: the band above still pans and zooms.
- Previous and next move through the hand without closing it, and it can open fully.
- The close button, Esc, the back gesture and a drag down close it. Focus returns to the card, and
  the page to where it was.

**Wide layouts:** the box across the top; Your hand and Your sky as tabs in the left column (400 px);
the sky in the centre; the pick on the right (440 px), as before.

**Art everywhere a game is named for choosing.** The hand, the box's suggestions, your sky, the ask
box's answers, the inspect card and the starter hands (three fanned thumbnails each) show the header
image. Newer games keep theirs under hashed addresses, so the catalogue export now records, per game,
the image's address when Steam's usual one (`/steam/apps/{id}/header.jpg`) would not find it, and
nothing otherwise. The browser tries that address, then the usual one, then a plate with the title.

**Themes.** Night, the stage as it was, stays the default; Matinee is the light theme. System
(the default setting) follows the device; Light and Dark override it, remembered in this browser and
set before the first paint. In Matinee:

- The page is paper, panels are near-white, text is ink.
- The two accents keep their jobs, darkened where they are text: crimson text #B0102E (6.9:1 on
  panels), violet text #4A2BB8 (8.8:1). Muted ink is 7.9:1 on panels and 6.9:1 on paper.
- The sky is a night window on the paper. The canvas and its pick markers are clipped to the band's
  rounded rectangle, so no star and no tap lands outside it. A view with no band (Architecture) has
  no sky.
- Anything printed on the sky (the title screen's poster, the sky's controls) keeps the night roles
  (`.night`), whatever the theme.

Components use role tokens (`--text`, `--muted`, `--surface`, `--line`, `--field`, `--track`,
`--offset`, `--panel-shadow`) and never raw night colours for text or fills.

**The show** (amended, #120). The first version of this layout squeezed the deal into the band:
on a phone it played in a third of the screen under the box and the tabs, the cards fell behind
them, and the AHA! burst landed on the tabs. By day it played in the small window. The full show is
what makes the demo, so the deal has the stage again, from Find until the Ace's confetti has fallen
(2.6 s after the last card lands):

- On a phone the band takes the screen below the header, and everything else waits, in place, out of
  sight.
- By day the window opens to the whole page ("house lights down"), with a 600 ms transition, and
  closes after the deal.
- Skip sits on the sky and ends the show at once.
- On a phone the hand is then dealt in card by card, and the Ace's card turns over in its sheet, as
  it does beside the sky on a wide screen.
- With reduced motion there is no show: the cards appear in place and the sheet opens.

## Consequences

- On a phone the first screen shows the box, the tabs, the sky with the picks and the top of the
  hand. A pick and its reason lines are visible together.
- Two themes to keep accessible: the end-to-end tests run axe on every view in both, including the
  open sheet, and check that each theme is the one the device asks for.
- Steam's CDN is a dependency for pictures; when it fails, plates keep the layout whole.
- The catalogue gains an optional `art` column; older catalogues without it still load.
- The deal and its effects are unchanged, and so are the themed words. The tabs carry the names Your
  hand and Your sky; the headings they replace remain for screen readers.

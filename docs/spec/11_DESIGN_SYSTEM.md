# 11 · Design system: "Unmasked"

A black-box recommender wears a mask; Whyfinder takes it off. The demo is a stage at night. Every
star is a game, placed by the players it shares with other games. Your games are the cast. When you
ask for picks, ten cards are dealt into the sky, Ace to 10, and every card shows its hand: the lines
between your stars and a pick are the exact reasons. The sky carries the spectacle; the reading
panels stay solid and calm. Decision records: [ADR-0018](../decisions/ADR-0018-unmasked.md), and
[ADR-0024](../decisions/ADR-0024-sky-and-hand.md) for the layout, the art cards and the light
theme (closeness and flashes: ADR-0017; motion: ADR-0016).

Tokens: [`docs/design/tokens.css`](../design/tokens.css). Logo: [`docs/design/logo.svg`](../design/logo.svg).

## Principles

1. **The metaphor carries meaning.** Lines exist only where an attribution exists, and line weight is
   the contribution share. Star colour is closeness to your taste. A card's rank is its place in your
   ten and its suit is the part of the model that carried it. Nothing decorative pretends to be data.
2. **One moment of spectacle.** The deal is the memorable moment. Everything around it is quiet:
   solid panels, sentence-case reading text, no glow behind text.
3. **Evidence from people, not only numbers.** Each pick shows the game itself (Steam art and store
   link), what its players say and the words both communities use, next to the exact shares.
4. **Human words.** Plain verbs and sentence case in everything you read. Poster capitals only for
   titles and labels. The technical story lives in Under the hood and Architecture.
5. **Respect the viewer.** Flashes are capped, effects and sound can be turned down or off, and reduced
   motion turns every effect off.

## Colour

| Token | Hex | Use |
| --- | --- | --- |
| `--ink` (`--bg`) | `#0B0710` | the sky, the page |
| `--velvet` (`--surface`) | `#160B1B` | panels (97% opaque) |
| `--raised` | `#241329` | hover, selected rows |
| `--seam` (`--line`) | `#3A1E40` | borders, rules (non-text) |
| `--silver` (`--metal` at night) | `#D6DBE8` | the observatory's metal (ADR-0027): the rete, the chart frame, plate rules and ornament; structure, never a second accent |
| `--pewter` (`--metal` by day) | `#6B6577` | the same metal as engraving ink on paper |
| `--bone` (`--text`) | `#F7EFE6` | body text, your stars, card faces, tickets, balloons |
| `--ash` (`--muted`) | `#BCAAB9` | secondary text |
| `--crimson` (`--pick`) | `#D1173A` | the pick, the primary action, hearts; never text on dark |
| `--crimson-hot` | `#FF2E4F` | light only: spotlight, bursts, reason lines |
| `--crimson-text` (`--pick-text`) | `#FF5C72` | crimson words on dark, focus ring |
| `--rose` | `#FF8FB1` | highlights |
| `--quantum` / `--quantum-text` (`--link`) | `#7B4DFF` / `#B9A2FF` | the graph: tags, studios, PageRank; clubs; links |
| `--club` | `#4A2BB8` | clubs printed on bone |
| `--on-bone` / `--on-bone-muted` | `#1A0E18` / `#5E4A58` | text on bone |
| `--good`, `--cold` (`--bad`) | `#7FE0B0`, `#74D4E6` | verified; a game that pulls away (negative contribution) |

Two accents with fixed jobs: crimson is "the pick and what to do next", violet is "the graph".

### Themes (ADR-0024)

Night (above) and Matinee, the light theme. Settings offers System (the default, following the
device), Light and Dark; the choice is remembered and set before the first paint. Components use
the role tokens (`--bg`, `--surface`, `--raised`, `--line`, `--line-strong`, `--text`, `--muted`,
`--link`, `--crimson-text`, `--quantum-text`, `--field`, `--track`, `--offset`, `--panel-shadow`,
`--pop-shadow`), never raw night colours for text or fills. Anything printed on the sky keeps the
night roles (`.night`) in either theme.

| Role in Matinee | Hex | Contrast |
| --- | --- | --- |
| `--bg` (paper) | `#F3EBE2` | |
| `--surface` (panels) | `#FFFCF8` | |
| `--raised` | `#F4E6EC` | |
| `--line` / `--line-strong` | `#DECDD6` / `#8C7785` | line-strong 4.0:1 on panels (field edges) |
| `--text` | `#1A0E18` | 18.3:1 on panels, 15.9:1 on paper |
| `--muted` | `#5E4A58` | 7.9:1 on panels, 6.9:1 on paper |
| `--crimson-text` | `#B0102E` | 6.9:1 on panels, 6.0:1 on paper |
| `--quantum-text`, `--link` | `#4A2BB8` | 8.8:1 on panels, 7.6:1 on paper |
| `--good`, `--cold` | `#1E6E45`, `#16697A` | ≥ 5.2:1 |

Crimson stays the fill of the pick and the primary action (bone on crimson 4.7:1). By day the sky is
a night window: the canvas and its markers are clipped to the band's rounded rectangle (18 px; 24 px
on the title screen), framed by a 1 px line and a soft shadow, and a view with no band has no sky.
Contrast (WCAG 2.1, computed): Bone ≥ 15.3:1, Ash ≥ 7.9:1, Crimson text ≥ 5.8:1, Quantum text
≥ 8.0:1, Rose ≥ 8.1:1 on every dark surface; ink on bone 16.5:1, muted ink on bone 7.1:1, crimson on
bone 4.7:1, club on bone 7.9:1; bone on the crimson button 4.7:1.

### Closeness

c = √(s / s_max), where s is a game's score and s_max the best score among games you do not own
(`web/src/lib/sky.ts`). Tiers, closest first:

| c | Tier | Plain words |
| --- | --- | --- |
| ≥ 0.9 | Twin star | about as close to your taste as a game gets here |
| ≥ 0.7 | Close orbit | close to your taste |
| ≥ 0.5 | Same constellation | shares a lot with your games |
| ≥ 0.3 | Neighbouring sky | some overlap with your games |
| < 0.3 | Distant light | little overlap with your games |

Colour modes (Settings, remembered; Starfall's saved choices map across), interpolated in OKLab from
distant to closest:

| Mode | Stops |
| --- | --- |
| Crimson and violet (default) | indigo, violet, orchid, rose, crimson |
| Crimson | maroon, deep crimson, crimson, pale rose (lightness rising) |
| Star temperature | red, orange, yellow, white, blue-white |

## Cards

The ten picks are a hand (`web/src/lib/cards.ts`). Rank 1 is the **Ace**, then 2 to 10. A pick's
score is exactly its EASE^R (co-play) part plus its PageRank (graph) part, summed over your games,
so the suit is computed, not chosen:

| Suit | When | Colour |
| --- | --- | --- |
| Hearts ♥ | the co-play part is at least the graph part: players in common carried it | crimson |
| Clubs ♣ | the graph part is larger: tags, studios and publishers carried it | violet |

Screen readers hear "Ace of hearts: XCOM 2, Twin star". The pick panel says how much of the score
the suit's part carried. Picks kept for variety say so in words.

## Type

| Role | Font (OFL, self-hosted) | Use |
| --- | --- | --- |
| Poster | Anton 400 | the wordmark, view and panel titles, section labels, card indices, numbers that matter; capitals |
| Names | Prata 400 | game titles, starter hands |
| Interface | Josefin Sans 400–700 (and italic) | everything you read, sentence case |
| Players | Comic Relief 400/700 | what players wrote, in speech balloons |
| Code | JetBrains Mono 500 | equations and source paths only |
| Engraved | IM Fell English 400 (and italic) | what is cut into the chart: star and cluster names in italic, the hours on the limb, the figures on the frame (ADR-0027) |

Anton and Comic Relief are Latin subsets in `web/src/assets/fonts/` with their licences; the rest
come from Fontsource. Scale: 13, 14.5, 16, 20, 27, 36 px; the wordmark is 132 px at most on the title
screen and 27 px in the bar.

**Wordmark.** WHY in crimson, FINDER in bone, Anton capitals slanted 8°, with two hard offset shadows
(deep crimson, then violet at 40%), like a poster printed slightly out of register. On the title screen
a crimson ribbon with forked ends sits beneath it: "Find your next game. Know why."

## Frames and shapes

- **Panels:** square, velvet, a 56 px crimson rule on the top edge, and a silver plate's border
  (ADR-0027): an engraved double rule, the inner one notched at each corner round a four-pointed
  star, painted with `border-image` so no layout moves. Data panels get a longer rule and a corner
  of crimson halftone. Section labels run on into a fading silver rule.
- **The chart frame** on the stage: a double silver rule with graduations between the rules that
  belong to the map (hours of 24 across it, degrees from +90 to −90 down it). They slide as the
  camera pans and divide finer as it zooms; hours in Roman numerals along the top, degrees down
  the left. A band under 260 px tall gets rules and marks without figures; the title screen has
  no frame. Every other view with a stage has one. The chosen pick is read by cross-wires: faint
  hairlines through it that stop short of the star, and a silver dart on each margin at its hour
  and its degree, locked to the star as the camera moves.
- **The rete** behind the stars: an astrolabe's limb with its 24 hours, the tropics, the ecliptic
  and two bands of guilloché, in silver at 22% (30% on the title screen).
- **Cards:** bone, 12 px corners, an inner rule 6 px in, corner indices (rank over suit; the bottom
  one turned upside down), and a hard 8 px shadow in the suit's colour. The pick card holds the Steam
  art as its picture with the closeness tier stamped across its corner.
- **Buttons:** slanted plates (−10°). Primary: crimson with a bone offset (an ink offset on bone).
  Ghost: words with a crimson underline.
- **Inputs:** bone with a crimson offset. The title-screen search is an admission ticket: a stub with a
  four-pointed star, a dashed perforation and "Admit one" along the edge.
- **Speech balloons** for player quotes: bone, ink text, a tail at the lower left, a violet offset.
- **Terms** both communities use: violet tickets with a dashed edge.
- **Markers and bullets:** four-pointed stars. Halftone dots for texture, never behind text.

## Layout

- **Title screen:** a centred poster on the stage: wordmark and ribbon, one paragraph, the ticket
  (the one box), a line on how to use it, and four starter hands fanned like cards, each with its
  three games' art fanned at the top. A spotlight falls from the top of the sky; a pool of dark sits
  behind the words so no star is ever under text. On phones the hands sit in a 2 × 2 grid. By day
  the poster sits in a rounded night window on the paper.
- **Discover, wide** (at least 1,100 px wide and 601 px tall): the box, the primary action and the
  filter chips across the top; tabs for Your hand and Your sky in the left column (400 px); the sky in
  the centre; the pick on the right (440 px).
- **Discover, stacked** (phones, tablets, phones held sideways): the box and the primary action
  (hidden while the picks are up to date); tabs for Your hand, Star map and Your sky, sticky at the
  top; a band of sky (30% of the screen, at least 210 px; Star map makes it 62%); then the tab's
  content. A tap on a card opens the pick in a sheet that stops below the band.

## Components

| Component | Notes |
| --- | --- |
| The box | One combobox to add a game or ask (ADR-0024): typing lists matching games with their art (arrow keys or a tap add one); Enter or Ask reads the text: titles join your sky, tags, price and years become filters (violet ticket chips you can remove), and the rest is asked (ADR-0023). The ticket on the title screen, where a description with a title deals at once; a bone field above Discover |
| Your sky | Your games with their art and hours (the weight), remove |
| Your hand | Ten art cards: the Steam art with a mini card (rank and suit on bone) on its corner, the title in Names type, the closeness star and tier, "picked for variety", and one reason ("Because you love Rust and Arma 3": the game that carried most, and the next if the first carried under 75%); dealt in as each card lands; a suit key beneath |
| Tabs | Your hand, Star map (stacked only), Your sky; poster capitals with a crimson underline, counts as badges; arrow keys move between them |
| Pick sheet | Stacked layouts: from the bottom edge to just below the band (at least 200 px, at most 74% of the screen), a grab handle, open fully, close; not modal; closed by its button, Esc, Back or a drag down; focus returns to the card |
| Game art | Steam's header image (460 × 215): the catalogue's address, then Steam's usual one, then a plate with the title on a small night sky |
| Feedback chips | On the pick (ADR-0025): Save for later (pressed: crimson, filled mark), I've played it, Not for me; outlined, 36 px tall |
| Filters panel | A native modal dialog: price and years as radio tiles, the 24 most common tags as toggles, a live count, Clear filters and Show my picks; a bottom sheet on phones |
| Notes | One at a time at the foot of the screen: ink with a crimson edge, what happened and an action (Undo, Back to mine, Deal the new hand); six seconds, ten with an action, held while hovered or focused; read out politely |
| Dramatic effects (ADR-0027) | One switch in the top bar (a comet when on, a star at rest when off; `aria-pressed`) and in Settings. On by default, remembered; off in effect under reduced motion, and the button's title says so. The page carries `<html data-drama>` |
| Error notes | After loading, a failure is a note, never a blank page: what went wrong and "Try again" or "Ask again"; the last hand stays, marked out of date. Only a load that fails replaces the page |
| Out-of-date hand | A crimson-edged note above the hand: "Your sky has changed since this hand was dealt. Deal the new hand" |
| Pick card | Previous and next with "Pick N of 10"; a bone card face: indices, Steam art (fallback plate), stamped tier, title, studio, year, price; then View on Steam; closeness scale; which suit and how much it carried; Because you love (exact shares, crimson co-play and violet graph parts); Players who also played X say (balloons); Other players say; Both communities talk about; What would change it; How it connects to your games |
| Settings | Theme (System, Light, Dark), star colours, sound and volume, impact effects |
| Inspect card | Click any star: a small bone card with its art, title, studio, price, tags, Add to your sky; beside its star, flipped to the other side near an edge, never off the screen |
| Sky controls | Zoom in, zoom out and recentre, 40 px squares in the top right of the sky's band (keys +, − and 0); hidden while cards are dealt |

### The sky's camera

The camera frames what matters (your stars and the picks), fitted on each axis to the band's shape.
Wheel, trackpad pinch, two-finger pinch, double tap on empty sky and the buttons move it; after that
it stays where you put it. Choosing another pick only pans, zooming out if it must, to bring that pick
and its reasons into view; new picks, a changed sky, Recentre and turning a phone frame again. On a
touch screen one finger scrolls the page vertically and drags the sky sideways; two fingers belong to
the sky, unless the page itself is pinch-zoomed, when they zoom the page so it can always be zoomed
back out.

## Motion (ADR-0016, ADR-0017, ADR-0018)

| Element | Motion | Reduced motion |
| --- | --- | --- |
| Sky | three parallax layers, twinkle, a crimson and violet nebula with halftone corners; a swaying spotlight on the title screen; the camera springs to frame what matters | static, jumps |
| The deal | per card, the 10 to the Ace: a spotlight cone and a turning four-pointed star find the spot; the card falls from the upper right, turning over (crimson back, bone face) with a streak; it bursts into its star: bone, halftone and violet shockwaves, shards, a short shake | cards appear in place |
| Impact frame | top three only: one inverted frame (bone, ink speed lines, a halftone ring), one ink frame with crimson lines, then a crimson bloom; at most three a second | none |
| The Ace | hangs in the spotlight before it falls, lands hardest, then a jagged crimson burst with "AHA!" pops in and confetti falls over the stage | none |
| Recolour | after the Ace lands, every star takes its closeness colour, rippling out from your stars | instant |
| Reasons | lines draw in, then light travels from your game to the pick | appear; no particles |
| Panels | rows are dealt in; the pick card turns over into place and its tier is stamped on | none |
| The show (ADR-0024) | from Find until 2.6 s after the last card lands, the deal has the stage: on a phone the band takes the screen below the header; by day the night window opens to the whole page (600 ms) and closes after; Skip sits on the sky; then the hand is dealt in card by card and, on a phone, the Ace's card turns over in its sheet | no show: cards in place, the sheet opens |
| Dramatic effects (ADR-0027), only with the setting on | the rete turns once in seven minutes; the dome's iris opens over the stage in 1.3 s as a hand is dealt; a comet crosses every 14 to 30 s while nothing falls; a band of light crosses the dealt card as it turns over and under the pointer; the cross-wires glide from the pick they read to the next | none of them; the rete rests and the cross-wires are simply on the pick |

The loop runs at full rate only while something moves and idles at about 20 fps for the twinkle;
it stops when the tab is hidden.

## Sound

Synthesized in the browser (`web/src/lib/sfx.ts`): a card flick as each card is dealt, a falling
whoosh (noise through a falling band-pass), the impact (sine thump, noise crack, a bell from a D major
pentatonic, with the Ace on the root an octave down), a brass "ta-da" and cymbal for the Ace, a lock-on
glissando, select (a card slide and a chime) and add (a twinkle). On by default; starts on the first
click or key; mute and volume are remembered.

## Accessibility

- Every star a card lands on has a keyboard button; the hand is the full alternative to the sky.
- Focus ring 2 px crimson text colour, offset 2 px (crimson on bone).
- Colour never carries meaning alone: tiers and suits are named, negative contributions have a minus sign.
- The deal can be skipped with Esc, Space, Enter, a click or the Skip button on the sky.
- Target: axe 0 violations on every view, the settings dialog and the open pick sheet, in both
  themes (NFR-09, FR-22), with dramatic effects on and off (FR-29).
- The rete, the chart frame and the plate rules are decoration: drawn on the canvas or as borders,
  never read out, and never the only carrier of meaning.
- The tabs are a tablist with arrow keys; the sheet is a labelled, non-modal dialog that returns focus.

## Logo

A Y-shaped constellation ("why"): two violet-joined bone stars and a centre star, with a crimson
four-pointed star below it (the pick), on ink with a corner of halftone. Wordmark: see Type.

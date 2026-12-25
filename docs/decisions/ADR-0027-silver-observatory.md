# ADR-0027: The silver observatory: an engraved sky, silver ornament, and dramatic effects you can turn off

- **Status:** Accepted
- **Date:** 2026-12-24
- **Deciders:** Robert Gerald Senasin
- **Issue:** #151

## Context

The site is a stage at night with a sky of games (ADR-0018, ADR-0024). The owner asked to keep the
space and add a Victorian, European register, in the manner of the game Silver Palace, with more
drama that a visitor can turn off, and for the site to stand out among sites that use the same
elements. A look at those sites, in December 2026, found:

- **A taste shown as a galaxy is now common.** [Sky of Sound](https://www.gadgetreview.com/sky-of-sound-maps-all-6291-spotify-genres-as-a-zoomable-star-universe)
  maps 6,291 Spotify genres as a zoomable field of stars, [Music Galaxy](https://www.producthunt.com/products/music-galaxy/launches)
  places 70,000 artists in 3D, [Stellar](https://apps.apple.com/us/app/-/id6759639587) draws one
  listener's taste as a galaxy, and [WikiGalaxy](https://experiments.withgoogle.com/chrome/wikigalaxy)
  did the same for Wikipedia. A sky alone no longer sets a site apart, and none of these says why
  two things are near each other. Whyfinder's exact reasons are still its own.
- **The ones remembered pair the map with a staged moment.** Google's [100,000 Stars](https://gizmodo.com/explore-the-galaxy-using-googles-new-star-map-called-10-5961689)
  is recalled for its guided tour and its score as much as its data.
- **Sites that win on craft commit to one period's language.** Awwwards' Site of the Month for
  February 2026, [The Renaissance Edition](https://www.spinxdigital.com/blog/best-website-design/),
  set a product changelog in Renaissance painting. A generic "space" look does not do this.
- **The period has an instrument that is already a sky.** An [astrolabe](https://alexboxer.com/astrolabe/)
  has a limb cut into 360 degrees and 24 hours, a plate of circles, and a turning rete of stars.
  Every part means something. Victorian engravers also had the rose engine, whose guilloché is made
  of nothing but orbits.
- **Silver Palace's world** is a Victorian metropolis built on a silver element, seen through a
  detective's eye and [described as regal and ornate](https://rpgamer.com/2026/07/silver-palace-anime-expo-2026-impression/):
  silver metalwork, engraving, gaslight. It is a reference for register, not something to copy.

## Decision

1. **The sky becomes an instrument, not a wallpaper.** Behind the stars sits a silver rete: an
   astrolabe's limb with its hours in Roman numerals, the tropics, the off-centre ecliptic, and two
   bands of guilloché. Over the stage is a chart's double-ruled frame whose graduations belong to
   the map: they slide when the camera pans and divide finer when it zooms, with hours along the
   top and degrees down the side. The frame reads the chosen pick with cross-wires and a dart on
   each margin (#157). The geometry is pure and tested (`web/src/lib/engrave.ts`); the
   drawing is in `web/src/lib/observatory.ts`.
2. **Silver is the metal, crimson stays the accent.** `--metal` is silver at night and engraving
   ink on paper. It is used for rules, frames and ornament only, so "one accent per view" holds.
   Panels carry an engraved double rule, notched at each corner round a four-pointed star; section
   labels run on into a silver rule. Names on the chart are set in IM Fell English italic, as on a
   star atlas. The poster wordmark, the cards and the deal are unchanged.
3. **Drama belongs to the visitor.** One setting, "Dramatic effects", in the top bar and in
   Settings, on by default and remembered in this browser. On: the rete turns once in seven
   minutes, the dome's iris opens over the stage on each deal, a comet crosses every 14 to 30
   seconds while nothing is falling, the dealt card catches the light, and the cross-wires glide
   from pick to pick. Off: the rete rests and
   none of these is drawn; the frame, the rete and the ornament stay, since they are not motion.
4. **Reduced motion wins.** While the device asks for reduced motion the effects are off whatever
   the setting says, and the button says so. The page carries the state in effect as
   `<html data-drama>`.

## Consequences

- The space theme now has a period and a material, and the map's frame gives panning and zooming
  a reading. No other site found in the survey frames its map as a working instrument.
- The sky draws one more image a frame (the rete, cut once into its own canvas of at most 1,600
  pixels) and a few dozen lines for the frame. The idle loop stays at about 20 fps.
- A new font, IM Fell English (OFL, two Latin files from Fontsource), is loaded.
- Older saved settings gain the new setting at its default; settings are parsed by a tested
  function that falls back value by value.
- axe finds no violations with effects on or off, in both themes (`observatory.spec.ts`).

## Alternatives considered

- **A full reskin in Victorian type and colour:** it would discard the poster identity and the
  card language of ADR-0018, which the owner asked to keep.
- **Ornament as images (damask, filigree PNGs):** heavy, fixed in one colour, and decoration with
  no meaning. Geometry drawn from the map's own coordinates is lighter and says something.
- **Effects on with no switch, trusting reduced motion alone:** many people who dislike motion
  never set that preference, and the owner asked for a switch.
- **WebGL bloom and dithering,** as in Awwwards' [ASTRODITHER](https://www.awwwards.com/sites/astrodither):
  striking, but a second renderer to maintain and a weaker fit with the engraved register.

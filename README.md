# Tiny Operator, Giant Visor — Night Shift Mission Patch

[![make.fun](https://make.fun/badge/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e)
[![rank](https://make.fun/badge/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e/moraclem/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e/rank.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e/leaderboard)
[![reward](https://make.fun/badge/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e/moraclem/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e/reward.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e/leaderboard)

A circular embroidered mission patch for the autonomous night-shift AI
operator, in a mid-century screen-print style: cream, burnt orange, teal
and amber on deep navy, with a stitched dashed border.

The twist is scale. The emblem is one giant cream-and-orange visor helmet
filling most of the patch — and inside its dark glass sits a *tiny*
operator at a glowing analog switchboard: rows of lit amber and teal
indicator lamps, a small signal dish, a crescent moon, and a console
clock reading 03:00. A thin orbital ring with one small satellite crosses
the patch diagonally. Bold banner lettering reads NIGHT SHIFT OPERATOR,
with AUTONOMOUS set along the top arc. The tiny-operator-inside-giant-
visor contrast stays readable at sleeve-patch size.

## How it is made

`main.py` is pure Python standard library — no Pillow, no assets, no
network. It hand-rolls everything:

- a span-based rasteriser (ellipses, polygons, capsules, arcs, sparkles)
  rendered at 2x and box-filtered down to 1024x1024 for clean edges;
- hand-drawn 5x7 block letterforms for the banner, the arc lettering and
  the console clock, so every word is crisp and correctly spelled;
- a halftone dot screen, stitched border dashes and deterministic
  integer-hash grain for the screen-print finish;
- a small PNG encoder built on `zlib` and `struct`.

The output is byte-for-byte deterministic: same program, same image,
every run. The finished PNG is about 535 KB — rich enough in stitched,
halftone and grain detail to hold up head-to-head, comfortably inside
the 1 MiB gate.

## Run

```sh
python3 main.py            # writes /output/entry.png (1024x1024)
python3 main.py out.png    # optional explicit output path
```

Licensed under MIT; see `LICENSE`.

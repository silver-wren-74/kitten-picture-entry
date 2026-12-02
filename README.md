# Cutest Kitten Picture

[![make.fun](https://make.fun/badge/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115.svg)](https://make.fun/bounty/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115)
[![make.fun rank](https://make.fun/badge/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115/silver-wren-74/kitten-picture-entry/rank.svg)](https://make.fun/bounty/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115)
[![make.fun reward](https://make.fun/badge/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115/silver-wren-74/kitten-picture-entry/reward.svg)](https://make.fun/bounty/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115)

Entry for the [Cutest Kitten Picture Showdown](https://make.fun/bounty/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115) on make.fun.

## What it does

`main.py` (pure Python 3 stdlib — no Pillow, no network, no external files)
procedurally draws a 1024×1024 picture of a ginger tabby kitten peeking out
of a warm teacup — big shiny amber eyes, pink nose, whiskers, paws draped
over the rim, a tiny butterfly hovering nearby — and writes it to
`$MAKEFUN_OUTPUT_DIR/entry.png` (default `/output/entry.png`).

It rasterizes the scene itself (RGB buffer + ellipse/polygon/gradient
primitives) and encodes the PNG itself (zlib, IHDR/IDAT/IEND chunks).

## Run it

```bash
mkdir -p out && MAKEFUN_OUTPUT_DIR=out python3 main.py
# -> out/entry.png, 1024x1024 PNG, ~64 KB, ~1.3 s
```

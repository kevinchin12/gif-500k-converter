---
name: gif-500k-converter
description: Convert video files or folders of short clips into compact looping GIFs under a target size such as 500KB. Use when the user needs GIF-only delivery, emoji/sticker GIFs, looping social media GIFs, batch MP4/MOV/WebM to GIF conversion, 240p GIF exports, color-banding reduction, or tradeoffs between original duration, time-compressed duration, frame rate, color count, and file size.
---

# GIF 500K Converter

## Overview

Use this skill to convert short videos into looping GIFs while controlling file size, duration, frame rate, resolution, color count, and color banding. Prefer the bundled script for repeatable batch work.

GIF has hard limits: file size is mostly controlled by duration, dimensions, frame rate, motion/detail, and color count. Do not promise "no banding"; instead minimize visible banding with more colors and error-diffusion dithering.

## Quick Start

Run the script from this skill directory:

```bash
python3 scripts/gif500.py /path/to/videos \
  --output /path/to/gifs \
  --target-kb 500 \
  --mode speed \
  --duration 3 \
  --size 240 \
  --square \
  --strategy balanced
```

Use `--mode speed` when the user wants the full clip content compressed into a shorter GIF, such as converting a 4 second video into a 3 second GIF without cutting off the end.

## Workflow

1. Inspect input videos with `ffprobe` before converting.
2. Choose the duration mode:
   - `trim`: use the first `--duration` seconds.
   - `speed`: preserve the full source action but time-compress it into `--duration` seconds.
   - `full`: preserve original duration.
3. Choose the visual constraint:
   - Use `--size 240 --square` for sticker-style 240p square GIFs.
   - Use `--size 320` or `--size 480` only when file size can exceed 500KB or the clip is very short.
4. Choose a strategy:
   - `balanced`: prefer 8fps, then reduce colors or fps only as needed.
   - `color`: prefer higher color counts to reduce banding, even if fps must drop.
   - `smooth`: prefer higher fps, accepting lower color counts.
5. Convert and keep only candidates under `--target-kb`. If no candidate passes, keep the smallest candidate and report the failure.
6. Verify final outputs for dimensions, fps, duration, and size.

## Practical Defaults

For GIF-only sticker delivery under 500KB:

```text
mode: speed
duration: 3 seconds
size: 240
square: true
strategy: balanced
dither: sierra2_4a
```

For better color smoothness:

```bash
python3 scripts/gif500.py input --output output --mode speed --duration 3 --size 240 --square --strategy color
```

For smoother motion:

```bash
python3 scripts/gif500.py input --output output --mode speed --duration 3 --size 240 --square --strategy smooth
```

## Decision Rules

- If colors show obvious steps or posterization, increase color priority before reducing resolution. Use `--strategy color`.
- If the GIF feels choppy, prefer `--strategy smooth` or shorten/compress duration before increasing resolution.
- If a full-duration GIF cannot fit under 500KB, try `--mode speed --duration 3` before dropping below 240p.
- If `8fps / 64 colors` is too large, try `7fps / 64 colors`, then `6fps / 96 or 80 colors` for color-sensitive content.
- If all profiles fail, explain which constraint is causing the failure instead of silently exporting an oversized file.

## Dependencies

Require `ffmpeg` and `ffprobe` on `PATH`.

Optional: `gifsicle` can reduce size further, but the script does not require it.

Install on macOS:

```bash
brew install ffmpeg gifsicle
```

## Script

Use `scripts/gif500.py`.

Useful commands:

```bash
python3 scripts/gif500.py --help
python3 scripts/gif500.py input.mp4 --output gifs --mode trim --duration 3 --size 240 --square
python3 scripts/gif500.py ./videos --output ./gifs --mode speed --duration 3 --target-kb 500 --strategy color
python3 scripts/gif500.py ./videos --output ./gifs --mode full --target-kb 500 --strategy color
```

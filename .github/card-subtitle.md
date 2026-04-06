---
name: Card-Style Video Subtitles
description: Create card-style subtitles (white rounded rectangle background + bold black text) using ASS format and burn into video with ffmpeg
---

# Card-Style Video Subtitles

Create TikTok/Shorts-style subtitle cards: white rounded rectangle background with bold black text, burned into video using ffmpeg + libass.

## Prerequisites

- `ffmpeg` with `--enable-libass` and `--enable-libfreetype`
- Input: `.srt` subtitle file + `.mp4` video
- Output: `.ass` subtitle file + burned `.mp4` video

## Architecture: Two-Layer ASS Approach

ASS `BorderStyle` cannot create rounded rectangles. Use **two layers**:

| Layer | Style | Purpose |
|---|---|---|
| 0 | **CardBG** | White rounded rectangle via `\p1` vector drawing |
| 1 | **CardText** | Black bold text centered on top |

## Step-by-Step

### 1. Analyze Video

```bash
ffprobe -v quiet -print_format json -show_streams video.mp4
```

Note: `width`, `height`, `duration`, `r_frame_rate`.

### 2. Calculate Card Dimensions

```
Card width  = PlayResX × 0.8        (e.g., 720 × 0.8 = 576)
MarginX     = (PlayResX - width) / 2 (e.g., 72)
Border radius = 20px
```

For the rounded rectangle coordinates (absolute, origin at top-left):
```
Left edge:   x1 = MarginX          (72)
Right edge:  x2 = PlayResX - MarginX (648)
Bottom edge: yBot = PlayResY × 0.85  (1090 for 1280-high video)
```

Height varies by line count (font size 34, line height ≈ 44px, padding 16px):
```
1-line: height = 76,  top = yBot - 76  = 1014
2-line: height = 120, top = yBot - 120 = 970
3-line: height = 164, top = yBot - 164 = 926
```

Text center Y = top + height/2:
```
1-line: cy = 1052
2-line: cy = 1030
3-line: cy = 1008
```

### 3. Generate Rounded Rectangle Drawing

Use ASS `\p1` drawing with cubic bezier curves. Template (r=20, k=11):

```
m (x1+r) top l (x2-r) top b (x2-r+k) top x2 (top+r-k) x2 (top+r) l x2 (bot-r) b x2 (bot-r+k) (x2-r+k) bot (x2-r) bot l (x1+r) bot b (x1+r-k) bot x1 (bot-r+k) x1 (bot-r) l x1 (top+r) b x1 (top+r-k) (x1+r-k) top (x1+r) top
```

Where `k = round(0.5523 × r)` is the bezier control point offset for circular arc approximation.

**Example** for 2-line card (x1=72, x2=648, top=970, bot=1090, r=20):
```
m 92 970 l 628 970 b 639 970 648 979 648 990 l 648 1070 b 648 1081 639 1090 628 1090 l 92 1090 b 81 1090 72 1081 72 1070 l 72 990 b 72 979 81 970 92 970
```

### 4. Create ASS File

```ass
[Script Info]
Title: Card Style Subtitles
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: CardBG,Arial,34,&H00FFFFFF,&H000000FF,&H00FFFFFF,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: CardText,Arial,34,&H00000000,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,1,0,1,0,0,5,0,0,0,1
```

Style notes:
- **CardBG**: `Alignment=7` (top-left) so `\pos(0,0)` makes drawing coordinates absolute. `PrimaryColour=white` is the fill color for `\p1`.
- **CardText**: `Alignment=5` (center) so `\pos(360,cy)` centers text. `Bold=-1` enables bold.

### 5. Create Dialogue Lines

For each subtitle, create **two** dialogue lines:

```ass
; Background rounded rectangle (Layer 0)
Dialogue: 0,START,END,CardBG,,0,0,0,,{\pos(0,0)\p1}[rounded rect drawing]

; Text on top (Layer 1)  
Dialogue: 1,START,END,CardText,,0,0,0,,{\pos(centerX,centerY)}Line 1\NLine 2
```

### 6. Line Breaking Rules

At font size 34 (Arial Bold), estimate ~30 characters per line within 576px card.

- Count characters per subtitle text
- If ≤ 30 chars → 1 line, use 1-line card height
- If ≤ 60 chars → 2 lines, break with `\N` at natural word boundary
- If > 60 chars → 3 lines, break with `\N` targeting ~equal line lengths
- Use `\N` (hard line break), NOT `\n` (soft break)

### 7. Burn Subtitles

```bash
ffmpeg -y -i input.mp4 -vf "ass=subtitle.ass" \
  -c:v libx264 -preset medium -crf 18 -c:a copy output.mp4
```

### 8. Verify

Extract frames at multiple timestamps and visually check:

```bash
ffmpeg -y -i output.mp4 -ss 00:00:03 -frames:v 1 -q:v 2 -update 1 preview.jpg
```

Verify:
- [ ] Card width is uniform across all subtitles
- [ ] Rounded corners are visible
- [ ] Text is centered within card
- [ ] Card bottom edge is consistent
- [ ] Text doesn't overflow card boundaries
- [ ] Card doesn't overlap with existing hardcoded subtitles

## Common Pitfalls

### ❌ Using BorderStyle=4 for card background
`BorderStyle=4` (opaque box) creates per-character boxes, not a unified card. It also doesn't support rounded corners.

### ❌ Using BorderStyle=3 with large Outline
Creates per-line boxes that may not merge properly. No border radius support.

### ❌ Using \an5 for \p1 drawings
`\an5` with `\p1` drawing causes unpredictable positioning. Use `\an7` with `\pos(0,0)` and draw at absolute coordinates instead.

### ❌ Forgetting ScaledBorderAndShadow
Without `ScaledBorderAndShadow: yes`, drawing coordinates won't scale properly with video resolution.

## Adapting for Different Videos

Scale all values proportionally to PlayRes:

```
For 1080x1920 video (vs 720x1280 base):
  scale = 1080/720 = 1.5
  Card width = 576 × 1.5 = 864
  Font size  = 34 × 1.5 = 51
  Border radius = 20 × 1.5 = 30
  All Y coordinates × 1.5
```

## Reference

See working example in this directory:
- `subtitle.ass` — Complete ASS file with card-style subtitles
- `subtitle.png` — Reference screenshot of target style
- `transcript_vi.srt` — Source SRT file
- `output.mp4` — Final burned video

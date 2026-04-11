# Video Dub Pipeline — Chinese → Vietnamese

CLI pipeline tự động chuyển đổi video tiếng Trung (小红书/Douyin) sang tiếng Việt: tải video, nhận dạng giọng nói (Whisper), dịch sang tiếng Việt (LLM + glossary + topic detection), tạo thuyết minh (Edge-TTS), tự động phát hiện & blur phụ đề gốc (OCR + OpenCV), ghép video final với phụ đề tiếng Việt, tạo thumbnail hấp dẫn.

> 📖 **Người dùng mới?** Xem [GUIDE.md](GUIDE.md) — hướng dẫn từng bước dành cho người mới bắt đầu.

### Tính năng chính

- 🎯 **12 bước tự động** — từ URL đến video hoàn chỉnh + thumbnail
- 🔍 **Auto-OCR** — tự động phát hiện vùng phụ đề tiếng Trung (RapidOCR)
- 📚 **Glossary** — thuật ngữ Trung-Việt nhất quán (`glossary.json`)
- 🔄 **Translation Quality** — topic detection, validation, smart retry
- 🖼️ **Thumbnail** — auto-generate thumbnail hấp dẫn (Pillow)
- 👤 **Human-in-the-Loop** — review bản dịch + preview blur trước khi áp dụng
- 💾 **Config Snapshot** — resume job không mất cấu hình
- 🎨 **Card Subtitle** — phụ đề TikTok/Shorts style (nền trắng bo tròn + chữ đen đậm)
- 🎙️ **Voice Presets** — 3 preset giọng: energetic, clear, dramatic
- 🏷️ **Watermark** — logo tĩnh hoặc di chuyển (bouncing)
- 🎵 **BGM + Sticker** — nhạc nền + sticker overlay
- ⚡ **GPU Acceleration** — MPS (Apple Silicon) + VideoToolbox + CUDA
- 🔄 **Checkpoint/Resume** — tiếp tục từ bước bị lỗi
- ✏️ **Re-render** — sửa phụ đề và re-render video mà không cần chạy lại toàn bộ pipeline

## Pipeline

```
download → extract → stt(Whisper) → translate(LLM) → review(LLM)
                                                         ↓
                                              human_review [interactive]
                                                         ↓
                                                        tts(Edge-TTS)
                                                         ↓
              blur_preview [interactive] → blur(OpenCV) → compose → metadata → thumbnail → output/
```

**12 bước**:
1. **download** — Tải video từ URL (yt-dlp)
2. **extract** — Tách audio WAV + video-only MP4
3. **stt** — Whisper transcribe → SRT tiếng Trung (+ dedup segments)
4. **translate** — LLM dịch → SRT tiếng Việt (topic detection + glossary + validation + smart retry)
5. **review** — LLM chỉnh văn phong + cross-reference accuracy check (ZH↔VI)
6. **human_review** — 👤 Review bản dịch song ngữ (interactive)
7. **tts** — Edge-TTS → audio thuyết minh tiếng Việt
8. **blur_preview** — 👤 Preview vùng blur trên sample frames (interactive)
9. **blur** — Blur phụ đề gốc (auto-OCR hoặc manual `blur_regions.json`)
10. **compose** — Ghép video + audio + phụ đề + watermark + BGM + sticker
11. **metadata** — Dịch title/description, embed metadata, xuất `output/`
12. **thumbnail** — Tạo thumbnail từ frame tốt nhất + branding (Pillow)

> 👤 = bước human-in-the-loop, chỉ chạy khi bật `--human-review`

---

## Mục lục

- [Yêu cầu hệ thống](#yêu-cầu-hệ-thống)
- [Cài đặt](#cài-đặt)
- [Bắt đầu nhanh](#bắt-đầu-nhanh)
- [Sử dụng chi tiết](#sử-dụng-chi-tiết)
- [Human-in-the-Loop Review](#human-in-the-loop-review)
- [Các bước trong Pipeline](#các-bước-trong-pipeline)
- [CLI Flags Reference](#cli-flags-reference)
- [Cấu hình (config.yaml)](#cấu-hình-configyaml)
- [GPU Acceleration](#gpu-acceleration)
- [Blur Regions](#blur-regions)
- [Auto-OCR Blur Detection](#auto-ocr-blur-detection)
- [Glossary System](#glossary-system)
- [Thumbnail Generation](#thumbnail-generation)
- [Kiến trúc](#kiến-trúc)
- [Troubleshooting](#troubleshooting)
- [Phát triển](#phát-triển)

---

## Yêu cầu hệ thống

- Python 3.12 (khuyến nghị) hoặc 3.10+
- ffmpeg >= 5.0
- `uv` (khuyến nghị) hoặc `pip`
- API key của LLM provider (OpenAI, Anthropic, Gemini, Groq, Mistral, ...)

### Optional

- OpenCV (`opencv-python`) — tự cài qua dependencies, cần cho blur + blur preview
- RapidOCR (`rapidocr-onnxruntime`) — nếu dùng auto-detect subtitle regions (`--blur-regions auto`)
- Pillow (`Pillow`) — đã có sẵn qua whisper dependency, cần cho thumbnail generation

## Cài đặt

### macOS

```bash
# Cài ffmpeg
brew install ffmpeg

# Tạo virtual environment
uv venv --python 3.12 .venv
source .venv/bin/activate

# Cài dependencies
uv pip install -e .

# Cài thêm OCR (optional, cho auto-detect subtitle)
uv pip install -e ".[ocr]"

# Cấu hình API key
cp .env.example .env
# Sửa .env: thêm OPENAI_API_KEY (hoặc key provider khác)
```

### Linux (Ubuntu/Debian)

```bash
sudo apt install ffmpeg
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e .
cp .env.example .env
```

### Pip thay thế uv

```bash
python3.12 -m venv .venv && source .venv/bin/activate && pip install -e .
```

## Bắt đầu nhanh

```bash
# 1. Kích hoạt venv
source .venv/bin/activate

# 2. Chạy pipeline (basic)
python -m src.main run "https://youtube.com/watch?v=xxx"

# 3. Video output nằm tại output/<title>.mp4
```

Ví dụ nâng cao:

```bash
# Card subtitle + giọng energetic + blur subtitle gốc
python -m src.main run "https://..." \
  --subtitle-style card --voice-style energetic \
  --blur-regions default --bgm happy.mp3

# Auto-OCR: tự phát hiện vùng phụ đề + glossary tùy chỉnh
python -m src.main run "https://..." \
  --blur-regions auto --glossary glossary.json

# Tắt thumbnail + tắt topic detection
python -m src.main run "https://..." --no-thumbnail --no-topic-summary

# Review bản dịch trước khi TTS
python -m src.main run "https://..." --human-review

# Dry run — xem pipeline plan mà không chạy
python -m src.main run "https://..." --dry-run
```

---

## Sử dụng chi tiết

### Lệnh chính

| Lệnh | Mô tả |
|-------|--------|
| `run <URL>` | Chạy full pipeline |
| `resume --job <ID>` | Tiếp tục job bị lỗi/pause |
| `re-render --job <ID> --subtitle-file <PATH>` | Re-render video với phụ đề đã sửa |
| `config --show` | Hiện cấu hình hiện tại |
| `blur-init` | Tạo template `blur_regions.json` |
| `ocr-detect --video <PATH>` | Phát hiện vùng phụ đề bằng OCR (standalone) |
| `stats` | Xem analytics dashboard (thống kê jobs, steps, chi phí LLM) |

### Chạy pipeline

```bash
# Full pipeline
python -m src.main run "https://youtube.com/watch?v=xxx"

# Chạy từ step cụ thể (bỏ qua các step trước)
python -m src.main run "https://..." --from-step translate

# Chạy 1 step duy nhất (debug)
python -m src.main run "https://..." --step stt

# Dry run — hiển thị plan
python -m src.main run "https://..." --dry-run

# Debug mode
python -m src.main run "https://..." --verbose
```

### Resume job

Pipeline lưu checkpoint sau mỗi bước. Nếu bước nào lỗi, resume từ bước đó:

```bash
# Resume — tự load config snapshot từ job dir
python -m src.main resume --job abc123

# Resume với override
python -m src.main resume --job abc123 --tts-rate "+15%"
```

### Re-render với phụ đề tùy chỉnh

Sau khi pipeline hoàn thành, bạn có thể sửa file phụ đề SRT và re-render video mà không cần chạy lại toàn bộ pipeline:

```bash
# Sửa file phụ đề
nano temp/<job-id>/transcript_vi.srt

# Re-render — chỉ chạy lại tts → compose → metadata → thumbnail
python -m src.main re-render --job <job-id> --subtitle-file temp/<job-id>/transcript_vi.srt

# Re-render với override flags
python -m src.main re-render --job <job-id> \
  --subtitle-file edited.srt \
  --voice-style clear \
  --bgm m03.wav
```

**Cách hoạt động:**

1. Load config snapshot từ job dir (giữ nguyên settings gốc)
2. Copy file phụ đề mới vào job dir
3. Chạy lại 4 bước: TTS → Compose → Metadata → Thumbnail
4. Tái sử dụng video đã blur — không cần blur lại

> 💡 `--subtitle-file` chấp nhận cả đường dẫn tương đối và tuyệt đối. Hỗ trợ file `.srt` và `.ass`.

### Config Snapshot & Resume Workflow

Khi chạy `run`, pipeline lưu **toàn bộ config** vào `temp/<job-id>/config_snapshot.yaml`. Khi `resume`, config được load từ snapshot thay vì từ `config.yaml` — đảm bảo không mất bất kỳ setting nào.

**Cách hoạt động:**

1. `run "url" --bgm happy.mp3 --voice-style energetic` → lưu config snapshot
2. Pipeline lỗi tại bước `tts` → checkpoint saved
3. `resume --job abc123` → load config từ snapshot (bgm, voice-style, tất cả flags đều còn)
4. CLI flags khi resume **override** lên snapshot (nếu muốn thay đổi)

**Sửa config giữa các lần resume:**

```bash
# Mở config snapshot và sửa trực tiếp
nano temp/<job-id>/config_snapshot.yaml

# Resume — sẽ dùng config đã sửa
python -m src.main resume --job <job-id>
```

### Các lệnh khác

```bash
# Xem config hiện tại
python -m src.main config --show

# Tạo template blur_regions.json (project root)
python -m src.main blur-init

# Tạo template trong job dir
python -m src.main blur-init --job abc123

# Xem analytics dashboard
python -m src.main stats

# Xem chi tiết 1 job
python -m src.main stats --job abc123

# Export analytics
python -m src.main stats --export csv
python -m src.main stats --export json

# Xóa toàn bộ analytics data
python -m src.main stats --clear
```

---

## Human-in-the-Loop Review

Pipeline hỗ trợ 2 điểm dừng interactive để người dùng kiểm tra chất lượng trước khi tiếp tục.

### Bật/tắt

```bash
# Bật human review
python -m src.main run "https://..." --human-review

# Tắt (mặc định)
python -m src.main run "https://..." --no-human-review
```

Hoặc trong `config.yaml`:

```yaml
human_review:
  enabled: true       # Master toggle
  translation: true   # Review bản dịch
  blur: true          # Preview vùng blur
```

### Review bản dịch (Translation Review)

Sau bước `translate` + `review`, pipeline hiển thị bảng song ngữ Trung-Việt trên terminal:

```
┌─────┬────────────────────────────┬────────────────────────────┐
│  #  │ 中文 (Original)           │ Tiếng Việt (Translated)    │
├─────┼────────────────────────────┼────────────────────────────┤
│  1  │ 今天我们来聊聊这个话题     │ Hôm nay chúng ta hãy nói  │
│     │                            │ về chủ đề này              │
│  2  │ 首先我想说的是            │ Đầu tiên tôi muốn nói là  │
│ ... │ ...                        │ ...                        │
└─────┴────────────────────────────┴────────────────────────────┘

 📝 Translation Review
 [A] Approve — chấp nhận và tiếp tục
 [E] Edit   — mở editor để chỉnh sửa file SRT
 [S] Skip   — bỏ qua, dùng bản dịch hiện tại
```

- **[A] Approve**: Lưu thành `transcript_vi_human.srt`, pipeline tiếp tục
- **[E] Edit**: Mở `$EDITOR` (hoặc `config.human_review.editor`) với file SRT → sửa → lưu → approve
- **[S] Skip**: Bỏ qua, dùng bản dịch gốc

### Preview Blur Regions (Blur Preview)

Trước bước `blur`, pipeline extract 3 sample frames (10%, 50%, 90% thời lượng) và vẽ hình chữ nhật đỏ overlay lên vùng blur:

1. Lưu preview images: `temp/<job-id>/blur_preview_*.png`
2. Tự mở bằng `open` (macOS) hoặc `xdg-open` (Linux)
3. Hiển thị prompt trên terminal:

```
 🔍 Blur Preview — 3 sample frames saved
 [A] Approve — apply blur với regions hiện tại
 [E] Edit   — mở blur_regions.json trong editor
 [S] Skip   — bỏ qua blur, giữ video nguyên bản
```

### Workflow ví dụ

```bash
# Chạy với human review
python -m src.main run "https://..." --human-review --blur-regions default

# Pipeline chạy: download → extract → stt → translate → review
# → Pause: hiển thị bảng song ngữ
# → User nhấn [E] → mở editor → sửa 2 câu dịch sai → lưu
# → Pipeline tiếp tục: tts
# → Pause: hiển thị blur preview
# → User nhấn [A] → approve
# → Pipeline tiếp tục: blur → compose → metadata → done!
```

### SRT Priority Chain

Các bước `tts` và `compose` tự động chọn file SRT tốt nhất theo thứ tự ưu tiên:

1. `transcript_vi_human.srt` — bản được user approve/edit (human review)
2. `transcript_vi_reviewed.srt` — bản được LLM chỉnh văn phong (review step)
3. `transcript_vi.srt` — bản dịch gốc (translate step)

---

## Các bước trong Pipeline

### Bảng tổng quan

| # | Step | Mô tả | Input | Output |
|---|------|--------|-------|--------|
| 1 | download | Tải video từ URL (yt-dlp) | URL | `original.mp4`, `video_meta.json` |
| 2 | extract | Tách audio + video, áp dụng trim | `original.mp4` | `audio.wav`, `video_only.mp4` |
| 3 | stt | Whisper transcribe → SRT tiếng Trung | `audio.wav` | `transcript_zh.srt` |
| 4 | translate | LLM dịch → SRT tiếng Việt (topic + glossary + validation) | `transcript_zh.srt` | `transcript_vi.srt` |
| 5 | review | LLM chỉnh văn phong + accuracy check (ZH↔VI) | `transcript_vi.srt` | `transcript_vi_reviewed.srt` |
| 6 | human_review | 👤 Review bản dịch (interactive) | SRT tiếng Việt | `transcript_vi_human.srt` |
| 7 | tts | Edge-TTS → Audio thuyết minh | SRT tiếng Việt (best) | `voiceover_vi.wav` |
| 8 | blur_preview | 👤 Preview vùng blur (interactive) | `video_only.mp4` | `blur_preview_*.png` |
| 9 | blur | Blur phụ đề gốc bằng OpenCV | `video_only.mp4` | `video_blurred.mp4` |
| 10 | compose | Ghép video + audio + subtitle + overlays | video + audio + SRT | `final.mp4` |
| 11 | metadata | Dịch title, embed metadata, xuất output | `final.mp4` | `output/<title>.mp4` |
| 12 | thumbnail | Tạo thumbnail + branding + resize | `final.mp4` | `output/<title>_thumb_*.jpg` |

### File trung gian (`temp/<job-id>/`)

| File | Tạo bởi | Dùng bởi |
|------|---------|----------|
| `original.mp4` | download | extract |
| `video_meta.json` | download | metadata |
| `audio.wav` | extract | stt |
| `video_only.mp4` | extract | blur_preview, blur |
| `transcript_zh.srt` | stt | translate |
| `transcript_vi.srt` | translate | review, human_review, tts*, compose* |
| `transcript_vi_reviewed.srt` | review | human_review, tts*, compose* |
| `transcript_vi_human.srt` | human_review | tts*, compose* |
| `voiceover_vi.wav` | tts | compose |
| `video_blurred.mp4` | blur | compose |
| `blur_regions.json` | blur-init / user | blur_preview, blur |
| `blur_preview_*.png` | blur_preview | user (preview) |
| `final.mp4` | compose | metadata |
| `state.json` | pipeline | pipeline (checkpoint/resume) |
| `config_snapshot.yaml` | pipeline | pipeline (resume) |
| `thumbnail_base.jpg` | thumbnail | — (intermediate) |
| `thumbnail_branded.jpg` | thumbnail | — (intermediate) |

> \* Chọn theo [SRT Priority Chain](#srt-priority-chain): human > reviewed > original

---

## CLI Flags Reference

### Flags chung (run & resume)

| Flag | Mặc định | Mô tả |
|------|----------|--------|
| `--config PATH` | `config.yaml` | Đường dẫn đến file config |
| `--verbose` | `false` | Bật debug logging |
| `--dry-run` | `false` | Chỉ hiển thị plan, không chạy |

### Human Review

| Flag | Mặc định | Mô tả |
|------|----------|--------|
| `--human-review` | `false` | Bật human-in-the-loop review |
| `--no-human-review` | — | Tắt human review (override config) |

### Pipeline Control

| Flag | Mặc định | Mô tả |
|------|----------|--------|
| `--blur-regions PATH` | `null` | File JSON blur regions, `"default"`, `"auto"` (OCR), hoặc `"skip"` |
| `--bgm PATH` | `null` | Nhạc nền: file hoặc tên trong thư mục `bgm/` |
| `--sticker NAME` | `null` | Sticker overlay: tên subfolder trong `stickers/` |
| `--parallel` | `false` | Chạy song song STT+Blur branches |
| `--keep-temp` | `false` | Giữ temp files sau khi hoàn thành |
| `--no-metadata` | `false` | Bỏ qua bước metadata |
| `--skip-tts` | `false` | Bỏ qua TTS — chỉ subtitle + BGM (yêu cầu `--bgm`) |
| `--voice-style STYLE` | — | Preset giọng TTS: `energetic`, `clear`, `dramatic` |
| `--skip-review` | `false` | Bỏ qua bước review script (LLM) |
| `--no-thumbnail` | `false` | Bỏ qua bước thumbnail |
| `--thumbnail-text TEXT` | — | Override text hiển thị trên thumbnail |
| `--no-analytics` | `false` | Tắt tracking metrics cho lần chạy này |
| `--subtitle-file PATH` | `null` | File phụ đề tùy chỉnh (`.srt` hoặc `.ass`), bỏ qua stt/translate/review |
| `--output PATH` | `null` | Thư mục output (chỉ lệnh `run`) |
| `--from-step STEP` | — | Chạy từ step cụ thể |
| `--step STEP` | — | Chạy 1 step duy nhất |

### Output / Video Quality

| Flag | Mặc định | Mô tả |
|------|----------|--------|
| `--video-codec CODEC` | `libx264` | Codec: `libx264`, `libx265`, `h264_videotoolbox` |
| `--video-crf N` | `23` | Chất lượng video 0–51 (thấp = tốt hơn) |
| `--video-preset PRESET` | `medium` | Tốc độ encode: `ultrafast` → `veryslow` |
| `--audio-bitrate RATE` | `192k` | Bitrate audio: `128k`, `192k`, `320k` |
| `--hw-accel MODE` | `auto` | GPU encoding: `auto`, `true`, `false` |

### Subtitle

| Flag | Mặc định | Mô tả |
|------|----------|--------|
| `--subtitle-style STYLE` | `default` | `default` (classic ASS) hoặc `card` (TikTok-style) |
| `--subtitle-size N` | `24` | Cỡ chữ subtitle |
| `--subtitle-font FONT` | `Arial` | Font chữ subtitle |
| `--subtitle-display MODE` | `word` | `word` (từng từ) hoặc `segment` (cả câu) |

### TTS

| Flag | Mặc định | Mô tả |
|------|----------|--------|
| `--tts-voice VOICE` | `vi-VN-HoaiMyNeural` | Giọng Edge-TTS |
| `--tts-rate RATE` | `+0%` | Tốc độ nói: `"+10%"`, `"-5%"` |
| `--tts-pitch PITCH` | `+0Hz` | Cao độ: `"+2Hz"`, `"-1Hz"` |
| `--tts-volume VOL` | `+0%` | Âm lượng: `"+10%"`, `"-5%"` |

### STT / Whisper

| Flag | Mặc định | Mô tả |
|------|----------|--------|
| `--stt-model MODEL` | `medium` | Whisper model: `tiny`, `base`, `small`, `medium`, `large-v3` |
| `--stt-language LANG` | `zh` | Ngôn ngữ nguồn |
| `--device DEVICE` | `auto` | Device: `auto`, `cpu`, `cuda`, `mps` |

### Watermark

| Flag | Mặc định | Mô tả |
|------|----------|--------|
| `--no-watermark` | — | Tắt watermark |
| `--watermark-mode MODE` | `static` | `static` hoặc `moving` (bouncing) |
| `--watermark-opacity N` | `0.25` | Độ trong suốt (0.0–1.0) |
| `--watermark-position POS` | `bottom_right` | `top_left`, `top_right`, `bottom_left`, `bottom_right`, `center` |
| `--watermark-logo PATH` | `logo.png` | Đường dẫn file logo (PNG with alpha) |

### BGM

| Flag | Mặc định | Mô tả |
|------|----------|--------|
| `--bgm-volume N` | `0.1` | Âm lượng nhạc nền (0.0–1.0) |
| `--bgm-fade-in N` | `2.0` | Fade-in (giây) |
| `--bgm-fade-out N` | `3.0` | Fade-out (giây) |

### Blur

| Flag | Mặc định | Mô tả |
|------|----------|--------|
| `--blur-strength N` | `15` | Cường độ Gaussian blur |
| `--blur-mode MODE` | `blur` | `blur` hoặc `subtitle_overlay` |
| `--ocr-samples N` | `9` | Số frames sample cho OCR detection |
| `--ocr-confidence N` | `0.5` | Ngưỡng confidence OCR (0.0–1.0) |

### LLM / Translation

| Flag | Mặc định | Mô tả |
|------|----------|--------|
| `--llm-model MODEL` | `openai/gpt-4o-mini` | LLM model (format LiteLLM: `provider/model`) |
| `--llm-temperature N` | `0.3` | Nhiệt độ LLM (0.0–2.0) |
| `--translation-model MODEL` | `openai/gpt-4o-mini` | Model riêng cho dịch |
| `--glossary PATH` | `null` | File glossary JSON (thuật ngữ Trung-Việt) |
| `--no-topic-summary` | `false` | Tắt topic detection tự động |

### Sticker

| Flag | Mặc định | Mô tả |
|------|----------|--------|
| `--sticker-position POS` | `top_right` | Vị trí sticker |
| `--sticker-opacity N` | `0.9` | Độ trong suốt (0.0–1.0) |
| `--sticker-duration N` | `5.0` | Thời gian hiển thị mỗi sticker (giây) |

### Transform (chống trùng lặp)

| Flag | Mặc định | Mô tả |
|------|----------|--------|
| `--trim-in N` | `0.0` | Cắt N giây đầu |
| `--trim-out N` | `0.0` | Cắt N giây cuối |
| `--zoom N` | `1.0` | Zoom out (0.8–1.0, 1.0 = tắt) |
| `--flip` | `false` | Lật ngang video |
| `--rotate N` | `0.0` | Xoay ngẫu nhiên (độ, 0 = tắt) |
| `--border N` | `0` | Viền (pixel, 0 = tắt) |
| `--border-color COLOR` | `random` | Màu viền: `"random"` hoặc hex `"#FF0000"` |
| `--brightness N` | `0.0` | Biên độ sáng ngẫu nhiên (0 = tắt) |
| `--contrast N` | `0.0` | Biên độ tương phản ngẫu nhiên (0 = tắt) |
| `--saturation N` | `0.0` | Biên độ bão hòa ngẫu nhiên (0 = tắt) |
| `--noise N` | `0` | Nhiễu vô hình (0–10, 0 = tắt) |

---

## Cấu hình (config.yaml)

File `config.yaml` chứa toàn bộ cấu hình mặc định. CLI flags override lên config. Xem config hiện tại:

```bash
python -m src.main config --show
```

### Tham chiếu Config đầy đủ

#### `llm:` — LLM Provider

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `model` | string | `openai/gpt-4o-mini` | LLM model — format LiteLLM: `provider/model` |
| `api_base` | string | `null` | Base URL cho OpenAI-compatible endpoint |
| `fallback_model` | string | `null` | Fallback model khi model chính lỗi |
| `temperature` | float | `0.3` | Nhiệt độ sampling |
| `max_retries` | int | `3` | Số lần retry khi lỗi |
| `timeout` | int | `60` | Timeout (giây) |

#### `stt:` — Whisper STT

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `model` | string | `medium` | Whisper model: `tiny`, `base`, `small`, `medium`, `large-v3` |
| `language` | string | `zh` | Ngôn ngữ nguồn |
| `device` | string | `auto` | Device: `auto`, `cpu`, `cuda`, `mps` |

#### `translation:` — Dịch thuật

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `model` | string | `openai/gpt-4o-mini` | Override LLM model cho dịch |
| `batch_size` | int | `10` | Số segments mỗi API call |
| `context_window` | int | `2` | Số câu context trước/sau batch |
| `length_aware` | bool | `true` | Gợi ý LLM dịch ngắn gọn phù hợp thời lượng |
| `target_syllable_rate` | float | `4.5` | Tốc độ âm tiết tiếng Việt mục tiêu (syllables/sec) |
| `glossary_path` | string | `null` | Path đến file glossary JSON |
| `topic_summary` | bool | `true` | Bật topic detection tự động (LLM phân tích nội dung) |
| `max_retries` | int | `2` | Số lần retry khi validation phát hiện lỗi dịch |

#### `review:` — LLM Script Review

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `enabled` | bool | `true` | Bật/tắt bước review văn phong |
| `style` | string | `null` | Voice style: `energetic`, `clear`, `dramatic` |
| `custom_prompt` | string | `null` | Custom style description (override style preset) |
| `model` | string | `null` | Override LLM model |
| `batch_size` | int | `10` | Segments mỗi LLM call |

#### `tts:` — Edge-TTS

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `voice` | string | `vi-VN-HoaiMyNeural` | Giọng TTS tiếng Việt |
| `rate` | string | `+0%` | Tốc độ nói |
| `pitch` | string | `+0Hz` | Cao độ |
| `volume` | string | `+0%` | Âm lượng |
| `max_speed_factor` | float | `1.8` | Max speed-up (atempo) |
| `min_speed_factor` | float | `0.8` | Min slow-down (atempo) |
| `adaptive_rate` | bool | `true` | Điều chỉnh rate per-segment |
| `max_tts_rate_boost` | string | `+30%` | Max Edge-TTS rate increase per segment |
| `overlap_protection` | bool | `true` | Trim clips overflow vào segment tiếp |
| `speed_mode` | string | `uniform` | `uniform` (đều) hoặc `adaptive` (per-segment) |
| `speed_tolerance` | float | `0.1` | ±10% deviation cho uniform mode |
| `max_overlap_seconds` | float | `0.3` | Max overlap (giây) trước khi trim |

#### `blur:` — Blur Subtitle

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `blur_strength` | int | `15` | Cường độ Gaussian blur |
| `regions_file` | string | `blur_regions.json` | File JSON chứa vùng blur |
| `mode` | string | `blur` | `blur` hoặc `subtitle_overlay` |
| `ocr_sample_count` | int | `9` | Số frames sample cho OCR |
| `ocr_min_confidence` | float | `0.5` | Ngưỡng confidence OCR |
| `ocr_min_frame_ratio` | float | `0.3` | Tỉ lệ frames tối thiểu detect cùng vùng |
| `ocr_padding_pct` | float | `2.0` | Extra padding quanh vùng detected (%) |

#### `output:` — Video Output

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `format` | string | `mp4` | Format output |
| `video_codec` | string | `libx264` | Video codec |
| `video_crf` | int | `23` | Chất lượng (0–51, thấp = tốt) |
| `video_preset` | string | `medium` | Encode speed |
| `audio_codec` | string | `aac` | Audio codec |
| `audio_bitrate` | string | `192k` | Audio bitrate |
| `subtitle_font` | string | `Arial` | Font chữ |
| `subtitle_size` | int | `24` | Cỡ chữ |
| `subtitle_color` | string | `&H00FFFFFF` | Màu chữ (ASS format) |
| `subtitle_outline` | int | `2` | Viền chữ |
| `subtitle_display` | string | `word` | `word` hoặc `segment` |
| `subtitle_style` | string | `default` | `default` hoặc `card` |
| `hw_accel` | string | `auto` | Hardware encoding |

#### `download:` — Tải video

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `quality` | string | `best` | Chất lượng tải |
| `format` | string | *(yt-dlp template)* | yt-dlp format string |
| `proxy` | string | `null` | Proxy URL |

#### `watermark:` — Logo Watermark

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `enabled` | bool | `true` | Bật/tắt watermark |
| `logo_path` | string | `logo.png` | File logo (PNG with alpha) |
| `mode` | string | `static` | `static` hoặc `moving` (bouncing) |
| `opacity` | float | `0.25` | Độ trong suốt |
| `scale_ratio` | float | `0.08` | Logo width = N% video width |
| `position` | string | `bottom_right` | Vị trí (static mode) |
| `padding` | int | `15` | Padding từ cạnh (px) |
| `speed_x` | int | `50` | Moving: tốc độ ngang (px/s) |
| `speed_y` | int | `30` | Moving: tốc độ dọc (px/s) |

#### `bgm:` — Nhạc nền

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `enabled` | bool | `false` | Bật khi dùng `--bgm` |
| `volume` | float | `0.15` | Âm lượng BGM (0.0–1.0) |
| `tts_volume_boost` | float | `1.5` | TTS boost khi trộn BGM |
| `fade_in` | float | `2.0` | Fade-in (giây) |
| `fade_out` | float | `3.0` | Fade-out (giây) |
| `loop` | bool | `true` | Loop nếu BGM ngắn hơn video |
| `library_dir` | string | `bgm` | Thư mục chứa file BGM |

#### `sticker:` — Sticker Overlay

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `library_dir` | string | `stickers` | Thư mục gốc chứa subfolder sticker |
| `duration` | float | `5.0` | Thời gian hiển thị mỗi sticker (giây) |
| `position` | string | `top_right` | Vị trí |
| `scale_ratio` | float | `0.12` | Sticker width = N% video width |
| `opacity` | float | `0.9` | Độ trong suốt |
| `padding` | int | `20` | Padding (px) |
| `fade_duration` | float | `0.5` | Fade in/out (giây) |

#### `transform:` — Chống trùng lặp

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `trim_in` | float | `0.0` | Cắt đầu (giây) |
| `trim_out` | float | `0.0` | Cắt cuối (giây) |
| `zoom` | float | `1.0` | Zoom out (0.8 = 20% out) |
| `flip_horizontal` | bool | `false` | Lật ngang |
| `rotation_max` | float | `0.0` | Xoay ngẫu nhiên (độ) |
| `border_width` | int | `0` | Viền (px) |
| `border_color` | string | `random` | Màu viền |
| `brightness_range` | float | `0.0` | Delta sáng |
| `contrast_range` | float | `0.0` | Delta tương phản |
| `saturation_range` | float | `0.0` | Delta bão hòa |
| `noise_strength` | int | `0` | Nhiễu (0–10) |

#### `pipeline:` — Runtime Settings

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `blur_regions` | string | `null` | `"default"`, `"skip"`, hoặc path JSON |
| `bgm` | string | `null` | Path hoặc tên file trong `bgm/` |
| `sticker` | string | `null` | Subfolder name trong `stickers/` |
| `parallel` | bool | `false` | Chạy song song |
| `keep_temp` | bool | `false` | Giữ temp files |
| `skip_metadata` | bool | `false` | Bỏ qua metadata step |
| `skip_tts` | bool | `false` | Bỏ qua TTS — chỉ subtitle + BGM (yêu cầu bgm) |
| `subtitle_file` | string | `null` | File phụ đề tùy chỉnh (`.srt`/`.ass`) |
| `thumbnail_text` | string | `null` | Override text trên thumbnail |

#### `human_review:` — Human-in-the-Loop

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `enabled` | bool | `false` | Master toggle |
| `translation` | bool | `true` | Review bản dịch trước TTS |
| `blur` | bool | `true` | Preview blur regions trước apply |
| `editor` | string | `null` | Override `$EDITOR` |
| `auto_open_preview` | bool | `true` | Tự mở preview image |

#### `thumbnail:` — Thumbnail Generation

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `enabled` | bool | `true` | Bật/tắt thumbnail generation |
| `sample_count` | int | `10` | Số frames ứng viên (sample 10%-90% video) |
| `text_overlay` | bool | `true` | Thêm title text lên thumbnail |
| `logo_overlay` | bool | `true` | Thêm logo watermark lên thumbnail |
| `gradient_overlay` | bool | `true` | Gradient đen ở dưới cho chữ dễ đọc |
| `quality` | int | `95` | Chất lượng JPEG output (1–100) |
| `platforms` | list | `["landscape"]` | Platform output: `landscape` 1280×720, `portrait` 1080×1920, `square` 1080×1080 |

#### `card_subtitle:` — Card-style Subtitle

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `card_width_ratio` | float | `0.8` | Card width = N% video width |
| `bottom_ratio` | float | `0.85` | Vị trí Y đáy card (% chiều cao) |
| `border_radius` | int | `20` | Bo tròn (px @ 720px) |
| `font_size` | int | `34` | Cỡ chữ (@ 720px) |
| `padding` | int | `16` | Padding trong card (px) |
| `line_height` | int | `44` | Chiều cao dòng (@ 720px) |
| `chars_per_line` | int | `30` | Max ký tự mỗi dòng |
| `bg_color` | string | `&H00FFFFFF` | Màu nền card (ASS &HAABBGGRR) |
| `text_color` | string | `&H00000000` | Màu chữ (ASS) |
| `font_name` | string | `Arial` | Font chữ |

#### `analytics:` — Analytics & Monitoring

| Field | Type | Mặc định | Mô tả |
|-------|------|----------|--------|
| `enabled` | bool | `true` | Bật/tắt tracking metrics per job (`--no-analytics`) |
| `db_path` | string | `analytics.db` | Đường dẫn SQLite database |
| `track_llm_cost` | bool | `true` | Tính chi phí LLM qua LiteLLM |

### Voice Style Presets

Dùng `--voice-style` để áp dụng preset giọng TTS + review style:

| Preset | Voice | Rate | Pitch | Volume | Review Style |
|--------|-------|------|-------|--------|-------------|
| `energetic` | `vi-VN-HoaiMyNeural` (nữ, miền Nam) | `+20%` | `+3Hz` | `+10%` | Lối nói tự nhiên, hào hứng |
| `clear` | `vi-VN-NamMinhNeural` (nam, miền Bắc) | `-5%` | `+0Hz` | `+5%` | Rõ ràng, chuyên nghiệp |
| `dramatic` | `vi-VN-NamMinhNeural` (nam, miền Bắc) | `-20%` | `-4Hz` | `+15%` | Chậm, trầm, kịch tính |

Giọng Edge-TTS tiếng Việt:
- `vi-VN-HoaiMyNeural` — Giọng nữ, miền Nam, nhẹ nhàng
- `vi-VN-NamMinhNeural` — Giọng nam, miền Bắc, trầm

### LLM Providers

Sử dụng [LiteLLM](https://docs.litellm.ai/) để hỗ trợ nhiều LLM provider. Đổi `model` trong `config.yaml` (format: `provider/model`):

| Provider | Ví dụ model | Env var |
|----------|-------------|---------|
| OpenAI | `openai/gpt-4o-mini` | `OPENAI_API_KEY` |
| MiniMax (OpenAI-compatible) | `openai/MiniMax-M2.5` | `OPENAI_API_KEY` + `llm.api_base` |
| Anthropic | `anthropic/claude-haiku` | `ANTHROPIC_API_KEY` |
| Google Gemini | `gemini/gemini-pro` | `GEMINI_API_KEY` |
| Groq | `groq/llama3-8b-8192` | `GROQ_API_KEY` |
| Mistral | `mistral/mistral-small-latest` | `MISTRAL_API_KEY` |
| Ollama (local) | `ollama/llama3` | không cần |

#### MiniMax (OpenAI-compatible)

```bash
cp .env.example .env
# Điền key thật:
# OPENAI_API_KEY=sk-...
```

```yaml
# config.yaml
llm:
  model: "openai/MiniMax-M2.5"
  api_base: "https://api.minimax.io/v1"
translation:
  model: "openai/MiniMax-M2.5"
```

> ⚠️ Không commit API key vào git. Kiểm tra: `python -m src.main config --show`

---

## GPU Acceleration

Với `device: auto`, pipeline tự phát hiện và dùng GPU tốt nhất:

| Component | Mac (Apple Silicon) | Linux (NVIDIA) | Ghi chú |
|-----------|-------------------|----------------|---------|
| Whisper STT | ✅ MPS (3-5x faster) | ✅ CUDA | Auto-fallback CPU nếu lỗi |
| FFmpeg encode | ✅ VideoToolbox (3-10x) | ❌ CPU (`libx264`) | `hw_accel: auto` |
| RapidOCR | ❌ CPU only | ✅ CPU (ONNX) | Không cần GPU, ~50MB |

### MPS Limitations (Apple Silicon)

Tested trên MacBook Pro M1, PyTorch 2.10.0, Whisper 20250625:

| Feature | MPS | Ghi chú |
|---------|-----|---------|
| fp16 | ❌ Broken | NaN logits khi sampling |
| word_timestamps | ❌ Broken | DTW dùng float64, MPS không hỗ trợ |
| fp16=False, word_timestamps=False | ✅ Hoạt động | **5.7x faster** so với CPU (model medium) |

Pipeline tự cấu hình đúng params cho MPS qua `get_whisper_transcribe_params(device)`.

> 💡 Trên M1 8GB, nên dùng model `small` hoặc `medium` để tránh hết bộ nhớ GPU.

---

## Blur Regions

Step blur dùng file `blur_regions.json` để xác định vùng cần blur. Tọa độ dạng **phần trăm (0-100)**, thời gian dạng `"HH:MM:SS"`, `"MM:SS"`, hoặc `"all"`.

### Format JSON

```json
{
  "regions": [
    {
      "x": 10,
      "y": 85,
      "width": 80,
      "height": 10,
      "start": "all",
      "end": "all",
      "label": "bottom subtitle"
    },
    {
      "x": 5,
      "y": 5,
      "width": 30,
      "height": 8,
      "start": "00:00:10",
      "end": "00:01:30",
      "label": "top-left watermark"
    }
  ]
}
```

### Tạo template

```bash
# Tạo template tại project root
python -m src.main blur-init

# Tạo trong job dir
python -m src.main blur-init --job abc123
```

### Sử dụng blur

```bash
# Dùng file blur_regions.json mặc định
python -m src.main run "https://..." --blur-regions default

# Dùng file custom
python -m src.main run "https://..." --blur-regions path/to/regions.json

# Bỏ qua blur
python -m src.main run "https://..." --blur-regions skip
```

### Preview workflow (với human review)

```bash
# Bật human review để preview blur trước khi apply
python -m src.main run "https://..." --blur-regions default --human-review

# Pipeline sẽ:
# 1. Extract 3 sample frames (10%, 50%, 90% thời lượng)
# 2. Vẽ hình chữ nhật đỏ overlay lên vùng blur
# 3. Lưu preview images + mở tự động
# 4. Prompt: [A]pprove / [E]dit JSON / [S]kip blur
```

Lưu ý:
- Đặt file trong thư mục job (`temp/<job-id>/blur_regions.json`)
- Nếu không có file → step blur bỏ qua, copy video nguyên bản
- Nhiều vùng có thể overlap thời gian (1 frame blur nhiều chỗ)
- Mode `subtitle_overlay`: thay vì blur, phủ nền trắng + chữ mới lên vùng subtitle

---

## Auto-OCR Blur Detection

Thay vì tạo `blur_regions.json` thủ công, dùng OCR để **tự động phát hiện** vùng phụ đề tiếng Trung trong video.

### Cách dùng

```bash
# Trong pipeline: auto-detect + blur
python -m src.main run "https://..." --blur-regions auto

# Standalone: chỉ detect, xuất blur_regions.json
python -m src.main ocr-detect --video path/to/video.mp4

# Với tuning
python -m src.main ocr-detect --video video.mp4 --samples 8 --confidence 0.5
```

### Flow hoạt động

1. **Sample frames** — Trích N frames đều từ 10%→90% video (`ocr_sample_count`, mặc định 9)
2. **OCR detect** — RapidOCR nhận dạng text trên mỗi frame
3. **Filter Chinese** — Chỉ giữ text có ≥30% ký tự CJK (Unicode U+4E00–U+9FFF)
4. **Cluster by Y** — Nhóm detections theo vị trí Y (tolerance 5% chiều cao frame)
5. **Threshold** — Chỉ giữ clusters xuất hiện trong ≥30% số frames sampled
6. **Generate JSON** — Xuất `blur_regions.json` với tọa độ phần trăm

### Config OCR

```yaml
# config.yaml
blur:
  ocr_sample_count: 9      # Số frames sample
  ocr_min_confidence: 0.5   # Ngưỡng confidence tối thiểu
  ocr_min_frame_ratio: 0.3  # Tỉ lệ frames tối thiểu detect cùng vùng
  ocr_padding_pct: 2.0      # Extra padding around detected regions (%)
```

### Cài đặt OCR engine

```bash
# RapidOCR (khuyến nghị, ~50MB, ONNX Runtime)
uv pip install -e ".[ocr]"

# Hoặc PaddleOCR (fallback, ~500MB)
pip install paddlepaddle paddleocr
```

Pipeline tự chọn engine: RapidOCR → PaddleOCR → lỗi (kèm hướng dẫn cài).

### Fallback chain

Khi dùng `--blur-regions auto`:

1. ✅ OCR detect thành công → dùng regions từ OCR
2. ⚠️ OCR lỗi/không detect được → fallback sang `blur_regions.json` mặc định (nếu có)
3. ❌ Không có fallback → skip blur, copy video nguyên bản

### Blur Preview + OCR

Khi bật `--human-review` với `--blur-regions auto`:

```
 🔍 Blur Preview — 3 sample frames saved (OCR auto-detected)
 [A] Approve — apply blur với regions OCR detected
 [E] Edit   — mở blur_regions.json trong editor
 [R] Re-detect — chạy lại OCR với params khác
 [S] Skip   — bỏ qua blur
```

---

## Glossary System

Hệ thống thuật ngữ Trung-Việt giúp dịch thuật **nhất quán** xuyên suốt video.

### Format `glossary.json`

```json
{
  "global": {
    "小红书": "Xiaohongshu",
    "抖音": "Douyin/TikTok",
    "视频号": "Video Account"
  },
  "categories": {
    "beauty": {
      "美白": "làm trắng da",
      "防晒": "chống nắng",
      "精华": "tinh chất (serum)"
    },
    "tech": {
      "算法": "thuật toán",
      "人工智能": "trí tuệ nhân tạo (AI)"
    },
    "food": {
      "火锅": "lẩu",
      "奶茶": "trà sữa"
    },
    "lifestyle": {
      "断舍离": "tối giản",
      "内卷": "nội quyển (rat race)"
    }
  }
}
```

- **`global`** — Thuật ngữ áp dụng cho mọi video
- **`categories`** — Thuật ngữ theo chủ đề (beauty, tech, food, lifestyle, education)

### Cách dùng

```bash
# CLI flag
python -m src.main run "https://..." --glossary glossary.json

# config.yaml
translation:
  glossary_path: "glossary.json"
```

### Topic Detection tự động

Khi bật `topic_summary: true` (mặc định), pipeline:

1. Gửi toàn bộ transcript tiếng Trung cho LLM
2. LLM trả về: **TOPIC** (chủ đề), **SUMMARY** (tóm tắt), **TERMS** (thuật ngữ tự phát hiện)
3. Pipeline auto-load category phù hợp từ glossary
4. Merge thuật ngữ tự detect + glossary → inject vào prompt dịch

```bash
# Tắt topic detection (dùng toàn bộ global glossary)
python -m src.main run "https://..." --no-topic-summary
```

### Translation Quality Pipeline

Quá trình dịch 4 giai đoạn:

1. **Topic Summary** → LLM phân tích nội dung → chọn category + detect thuật ngữ
2. **Translate** → Dịch batch với prompt chuyên biệt (topic context + glossary + category prompt)
3. **Validate** → Kiểm tra: residual Chinese, length ratio, empty, duplicates
4. **Smart Retry** → Nếu validation phát hiện lỗi → retry với feedback cụ thể (tối đa 2 lần)

5 category prompts tích hợp: **beauty** (mỹ phẩm), **tech** (công nghệ), **food** (ẩm thực), **lifestyle** (lối sống), **education** (giáo dục).

---

## Thumbnail Generation

Tự động tạo thumbnail hấp dẫn từ frame tốt nhất của video, có branding (gradient + title + logo) và resize cho nhiều platform.

### Cách dùng

```bash
# Mặc định: bật, tạo thumbnail cho platform landscape
python -m src.main run "https://..."

# Tắt thumbnail
python -m src.main run "https://..." --no-thumbnail

# Custom text trên thumbnail
python -m src.main run "https://..." --thumbnail-text "5 Bí Quyết Làm Đẹp"
```

### Frame Selection Algorithm

Pipeline sample N frames (mặc định 10) tại vị trí 10%→90% video, chấm điểm mỗi frame:

| Tiêu chí | Trọng số | Cách tính |
|-----------|----------|-----------|
| **Brightness** | 25% | Luminance trung bình, peak tại ~130 (phạt quá tối/sáng) |
| **Contrast** | 30% | Std deviation luminance — cao = đa dạng sáng tối |
| **Sharpness** | 45% | Variance của edge map (Pillow FIND_EDGES filter) |

Frame có điểm cao nhất được chọn làm thumbnail base.

### Branding

1. **Gradient overlay** — Gradient đen từ dưới lên (55%→100% chiều cao), alpha 0→180
2. **Title text** — Tên video tiếng Việt (lấy từ translated title hoặc `--thumbnail-text`), chữ trắng + shadow
3. **Logo** — Overlay logo (mặc định `logo.png`) ở góc trên phải, opacity 70%

### Multi-platform Output

| Platform | Kích thước | Tỉ lệ | Use case |
|----------|-----------|--------|----------|
| `landscape` | 1280×720 | 16:9 | YouTube |
| `portrait` | 1080×1920 | 9:16 | TikTok, Shorts, Reels |
| `square` | 1080×1080 | 1:1 | Instagram, Facebook |

Resize dùng **scale-to-cover** + **center-crop** (không bị méo).

### Config

```yaml
# config.yaml
thumbnail:
  enabled: true
  sample_count: 10
  text_overlay: true
  logo_overlay: true
  gradient_overlay: true
  quality: 95
  platforms:
    - landscape
    # - portrait    # Thêm nếu cần 1080×1920
    # - square      # Thêm nếu cần 1080×1080
```

### Output files

Thumbnails được lưu tại `output/`:

```
output/
├── <title>.mp4
├── <title>_thumb_landscape.jpg    # 1280×720
├── <title>_thumb_portrait.jpg     # 1080×1920
└── <title>_thumb_square.jpg       # 1080×1080
```

---

## Kiến trúc

### Cấu trúc thư mục

```
mmo-duplicate-video-flow/
├── src/
│   ├── main.py               # CLI entry point (argparse)
│   ├── pipeline.py            # Pipeline orchestrator (12 steps)
│   ├── config.py              # Config loader + 18 dataclasses
│   ├── models.py              # Segment, VideoMeta, StepResult, PipelineState
│   ├── cli_args.py            # CLI flag definitions + mapping to config
│   ├── steps/
│   │   ├── step1_download.py      # yt-dlp + ffprobe fallback
│   │   ├── step2_extract.py       # Tách audio/video + trim
│   │   ├── step3_stt.py           # Whisper transcribe + dedup segments
│   │   ├── step4_translate.py     # LLM batch translate + topic detection + glossary + validation
│   │   ├── step4b_review.py       # LLM script review + cross-reference accuracy check
│   │   ├── step5_tts.py           # Edge-TTS + adaptive rate
│   │   ├── step6_blur.py          # OpenCV blur / subtitle overlay + auto-OCR
│   │   ├── step7_compose.py       # FFmpeg compose + ASS + watermark + BGM
│   │   ├── step8_metadata.py      # Translate title + embed metadata
│   │   ├── step_thumbnail.py      # Thumbnail generation (frame selection + branding)
│   │   ├── step_human_review.py   # 👤 Interactive translation review
│   │   └── step_blur_preview.py   # 👤 Blur region preview + OCR re-detect
│   └── utils/
│       ├── ffmpeg_utils.py        # FFmpeg wrapper (run_ffmpeg, get_duration, ...)
│       ├── srt_utils.py           # SRT parse/write (pysrt → Segment)
│       ├── llm_client.py          # LiteLLM wrapper (llm_completion)
│       ├── device.py              # GPU detection (MPS/CUDA/CPU)
│       ├── file_utils.py          # Job dir, cleanup, sanitize filename
│       ├── logger.py              # Rich logging setup
│       ├── ocr_utils.py           # OCR text detection (RapidOCR/PaddleOCR)
│       ├── thumbnail_utils.py     # Frame scoring + branding + resize
│       ├── glossary.py            # Glossary loading + category matching
│       ├── translation_validator.py  # Translation quality validation
│       ├── ass_card.py            # Card-style ASS subtitle generation
│       ├── blur_subtitle_diagnostic.py  # Blur/subtitle alignment checker
│       └── blur_subtitle_visualizer.py  # Debug frame renderer
├── config.yaml                # Config mặc định
├── glossary.json              # Template glossary Trung-Việt (global + categories)
├── .env.example               # Template API keys
├── pyproject.toml             # Dependencies
├── bgm/                       # Thư mục nhạc nền
├── stickers/                  # Thư mục sticker (subfolders)
├── blur_regions.json          # Template vùng blur
├── logo.png                   # Logo watermark + thumbnail
├── temp/                      # Job directories (auto-created)
│   └── <job-id>/              # Mỗi job một thư mục riêng
└── output/                    # Video output + thumbnails (auto-created)
```

### Step Contract

Mỗi step function tuân theo contract:

```python
def step_function(input_path: Path, output_dir: Path, config: AppConfig, ...) -> StepResult
```

- **Luôn trả về `StepResult`** — không bao giờ raise exception (try/except bên trong)
- **Đo thời gian** — `time.time()` start/end → `duration_seconds`
- **Log progress** — `logger.info()` với 2-space indent cho step-level output
- **Private helpers** — `_helper()` cho logic nội bộ

`StepResult` chứa: `step_name`, `success`, `output_files`, `duration_seconds`, `error`

### Config System

```
AppConfig defaults (code) → config.yaml → CLI flags → config_snapshot.yaml
```

- `AppConfig` là root dataclass chứa 18 nested dataclasses
- `load_config()` tạo AppConfig defaults rồi merge YAML lên bằng `_merge_dict()`
- `save_config()` serialize AppConfig → YAML (cho config snapshot)
- `load_config_from_snapshot()` load snapshot → merge vào defaults
- CLI flags được map vào config bởi `apply_cli_overrides()` trong `cli_args.py`

### Checkpoint/Resume

- `state.json` lưu: `job_id`, `source_url`, `completed_steps`, `current_step`, `files`, timestamps
- `config_snapshot.yaml` lưu: toàn bộ config tại thời điểm start
- Resume: load state → load config snapshot → merge CLI overrides → tiếp tục từ step tiếp theo

---

## Troubleshooting

### Whisper MPS errors (Apple Silicon)

**Triệu chứng**: Output toàn ký tự lạ hoặc trống khi chạy trên MPS.

**Nguyên nhân**: fp16 bị broken trên MPS — NaN logits.

**Fix**: Pipeline tự handle, nhưng nếu vẫn lỗi:

```bash
# Force CPU
python -m src.main run "https://..." --device cpu
```

### yt-dlp empty metadata

**Triệu chứng**: Title/description trống khi dùng direct URL (không phải YouTube/Douyin).

**Nguyên nhân**: yt-dlp không extract được metadata từ direct MP4 URL.

**Fix**: Pipeline có ffprobe fallback tự động. Metadata sẽ lấy từ ffprobe (duration, resolution, fps).

### LLM timeout / rate limit

**Triệu chứng**: `translate` hoặc `review` step lỗi timeout.

**Fix**:

```yaml
# config.yaml — tăng timeout + retry
llm:
  timeout: 120
  max_retries: 5

# Hoặc dùng fallback model
llm:
  model: "openai/gpt-4o-mini"
  fallback_model: "groq/llama3-8b-8192"
```

### FFmpeg codec không hỗ trợ

**Triệu chứng**: `compose` step lỗi `Unknown encoder`.

**Fix**:

```bash
# Kiểm tra codec có sẵn
ffmpeg -encoders | grep h264

# Dùng libx264 (luôn có)
python -m src.main run "https://..." --video-codec libx264 --hw-accel false
```

### Resume mất config

**Triệu chứng**: Resume job nhưng các settings (bgm, blur-regions, voice-style...) bị mất.

**Fix**: Config snapshot đã giải quyết vấn đề này. Nếu job cũ (trước khi có snapshot):

```bash
# Gõ lại flags khi resume
python -m src.main resume --job abc123 --bgm happy.mp3 --blur-regions default
```

---

## Phát triển

### Thêm step mới

1. Tạo file `src/steps/step_<name>.py`
2. Implement hàm theo step contract:

```python
def my_step(input_path: Path, output_dir: Path, config: AppConfig) -> StepResult:
    start_time = time.time()
    try:
        # Logic ở đây
        return StepResult(
            step_name="my_step",
            success=True,
            output_files=["output_file.ext"],
            duration_seconds=time.time() - start_time,
        )
    except Exception as e:
        return StepResult(
            step_name="my_step",
            success=False,
            error=str(e),
            duration_seconds=time.time() - start_time,
        )
```

3. Import trong `pipeline.py` và thêm vào `ALL_STEPS`
4. Thêm case trong `_run_step()`

### Thêm LLM provider

1. Thêm env var vào `.env.example`
2. Đổi `model` trong `config.yaml` theo format LiteLLM: `provider/model`
3. Nếu provider là OpenAI-compatible: set `llm.api_base`
4. Xem danh sách provider: [LiteLLM docs](https://docs.litellm.ai/docs/providers)

### Dependencies

```
yt-dlp          — Video download
openai-whisper  — Speech-to-text
litellm         — LLM unified API
edge-tts        — Text-to-speech (Vietnamese)
pysrt           — SRT parsing/writing
pydub           — Audio processing
rich            — Terminal UI (tables, progress bars)
pyyaml          — Config loading
python-dotenv   — .env file loading
opencv-python   — Blur + frame extraction (optional, for blur step)
Pillow          — Thumbnail generation + frame scoring (auto-installed via whisper)
rapidocr-onnxruntime — OCR text detection (optional, install via `pip install -e ".[ocr]"`)
```

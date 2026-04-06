# 🏗️ Kiến Trúc Dự Án — Video Dub Pipeline

> Sơ đồ tổng quan kiến trúc, chia thành các khối chức năng riêng biệt.

---

## 1. Sơ đồ tổng quan hệ thống

```mermaid
graph TB
    subgraph USER["👤 USER"]
        CLI["CLI Command<br/><code>video-dub run URL</code>"]
        CONFIG_FILE["config.yaml"]
        ENV[".env (API Keys)"]
        ASSETS["Assets<br/>logo.png, glossary.json,<br/>blur_regions.json,<br/>bgm/, stickers/"]
    end

    subgraph ENTRY["🚪 ENTRY LAYER"]
        MAIN["main.py<br/>CLI Entry Point"]
        CLI_ARGS["cli_args.py<br/>Flag Groups Parser"]
        CONFIG["config.py<br/>Config Loader & Validator"]
    end

    subgraph CORE["⚙️ PIPELINE CORE"]
        PIPELINE["pipeline.py<br/>Orchestrator"]
        MODELS["models.py<br/>Data Models"]
        STATE["state.json<br/>Checkpoint"]
    end

    subgraph STEPS["📋 12 PIPELINE STEPS"]
        direction LR
        S1["① Download"]
        S2["② Extract"]
        S3["③ STT"]
        S4["④ Translate"]
        S5["⑤ Review"]
        S6["⑥ Human Review"]
        S7["⑦ TTS"]
        S8["⑧ Blur Preview"]
        S9["⑨ Blur"]
        S10["⑩ Compose"]
        S11["⑪ Metadata"]
        S12["⑫ Thumbnail"]
    end

    subgraph UTILS["🔧 UTILITIES"]
        LLM["llm_client.py<br/>LiteLLM Wrapper"]
        FFMPEG["ffmpeg_utils.py<br/>FFmpeg Wrapper"]
        SUBTITLE["ass_utils.py + ass_card.py<br/>+ srt_utils.py<br/>Subtitle Engine"]
        OCR["ocr_utils.py<br/>RapidOCR"]
        GLOSSARY["glossary.py<br/>Trung-Việt Glossary"]
        VALIDATOR["translation_validator.py<br/>Quality Check"]
        THUMB["thumbnail_utils.py<br/>Pillow Generator"]
        ANALYTICS["analytics_db.py + metrics.py<br/>SQLite Analytics"]
        DEVICE["device.py<br/>GPU Detection"]
        LOGGER["logger.py<br/>Rich Console"]
        FILES["file_utils.py<br/>Job Dir Manager"]
    end

    subgraph EXTERNAL["☁️ EXTERNAL SERVICES"]
        WHISPER["OpenAI Whisper<br/>(Local Model)"]
        LLM_API["LLM APIs<br/>OpenAI / MiniMax /<br/>Anthropic / Gemini"]
        EDGE_TTS["Edge-TTS<br/>(Microsoft)"]
        YT_DLP["yt-dlp<br/>(Video Download)"]
        FFMPEG_BIN["FFmpeg Binary<br/>(Video Processing)"]
    end

    subgraph OUTPUT["📦 OUTPUT"]
        FINAL["output/<br/>final.mp4 + metadata"]
        THUMBNAIL["thumbnail.jpg"]
        ANALYTICS_DB["analytics.db"]
    end

    CLI --> MAIN
    CONFIG_FILE --> CONFIG
    ENV --> CONFIG
    MAIN --> CLI_ARGS
    MAIN --> CONFIG
    MAIN --> PIPELINE
    PIPELINE --> MODELS
    PIPELINE --> STATE
    PIPELINE --> STEPS
    STEPS --> UTILS
    LLM --> LLM_API
    S3 --> WHISPER
    S7 --> EDGE_TTS
    S1 --> YT_DLP
    FFMPEG --> FFMPEG_BIN
    PIPELINE --> OUTPUT
    ANALYTICS --> ANALYTICS_DB
```

---

## 2. Sơ đồ Pipeline Flow (12 bước)

```mermaid
flowchart LR
    subgraph DOWNLOAD["🔽 DOWNLOAD"]
        S1["① download<br/>yt-dlp tải video"]
        S2["② extract<br/>Tách audio + video"]
    end

    subgraph AI_PROCESS["🧠 AI PROCESSING"]
        S3["③ stt<br/>Whisper → SRT tiếng Trung"]
        S4["④ translate<br/>LLM → SRT tiếng Việt"]
        S5["⑤ review<br/>LLM chỉnh văn phong"]
        S6["⑥ human_review 👤<br/>Review thủ công"]
    end

    subgraph AUDIO["🔊 AUDIO"]
        S7["⑦ tts<br/>Edge-TTS voiceover"]
    end

    subgraph VIDEO_PROC["🎬 VIDEO PROCESSING"]
        S8["⑧ blur_preview 👤<br/>Preview vùng blur"]
        S9["⑨ blur<br/>Blur phụ đề gốc"]
    end

    subgraph COMPOSE["🎞️ COMPOSE & OUTPUT"]
        S10["⑩ compose<br/>Ghép video + audio<br/>+ subtitle + watermark<br/>+ BGM + sticker"]
        S11["⑪ metadata<br/>Title/description"]
        S12["⑫ thumbnail<br/>Auto-gen thumbnail"]
    end

    S1 --> S2
    S2 --> S3
    S3 --> S4
    S4 --> S5
    S5 --> S6
    S6 --> S7
    S2 --> S8
    S8 --> S9
    S7 --> S10
    S9 --> S10
    S10 --> S11
    S11 --> S12

    style S6 fill:#fff3cd,stroke:#ffc107
    style S8 fill:#fff3cd,stroke:#ffc107
```

---

## 3. Khối chức năng chi tiết

### 3.1 🚪 Entry Layer — Điểm vào ứng dụng

```mermaid
graph LR
    subgraph ENTRY["Entry Layer"]
        MAIN["<b>main.py</b><br/>6 commands:<br/>run | resume | config<br/>blur-init | ocr-detect<br/>stats | re-render"]
        CLI_ARGS["<b>cli_args.py</b><br/>12 flag groups:<br/>common, transform, output,<br/>subtitle, tts, stt, watermark,<br/>bgm, blur, llm, sticker, pipeline"]
        CONFIG["<b>config.py</b><br/>17 config dataclasses<br/>load YAML → validate<br/>→ apply overrides"]
    end

    MAIN -->|"parse args"| CLI_ARGS
    MAIN -->|"load config"| CONFIG
    CLI_ARGS -->|"apply overrides"| CONFIG
```

| File | Chức năng | Ghi chú |
|------|-----------|---------|
| `main.py` | CLI entry, parse commands, dispatch | 6 commands: run, resume, config, blur-init, ocr-detect, stats, re-render |
| `cli_args.py` | Định nghĩa 12 nhóm CLI flags | Mỗi nhóm có `add_*_args()` + `_apply_*_overrides()` |
| `config.py` | Load YAML, validate, voice style presets | 17 dataclass configs, ưu tiên: env > yaml > defaults |

---

### 3.2 ⚙️ Pipeline Core — Bộ điều phối

```mermaid
graph TB
    subgraph PIPELINE["Pipeline Core"]
        ORCH["<b>pipeline.py</b><br/>class Pipeline"]
        RUN["run(url)<br/>Chạy full pipeline"]
        RESUME["resume(job_id)<br/>Tiếp tục từ checkpoint"]
        RERENDER["re_render(job_id)<br/>Re-render với subtitle mới"]
    end

    subgraph FEATURES["Tính năng"]
        CHECKPOINT["💾 Checkpoint/Resume<br/>state.json per job"]
        PARALLEL["⚡ Parallel Execution<br/>STT branch ∥ Blur branch"]
        METRICS["📊 Metrics Tracking<br/>Thời gian + chi phí LLM"]
        SNAPSHOT["📸 Config Snapshot<br/>Lưu config per job"]
    end

    ORCH --> RUN
    ORCH --> RESUME
    ORCH --> RERENDER
    ORCH --> CHECKPOINT
    ORCH --> PARALLEL
    ORCH --> METRICS
    ORCH --> SNAPSHOT
```

| Tính năng | Mô tả |
|-----------|-------|
| **Checkpoint** | Lưu `state.json` sau mỗi step → resume từ step bị lỗi |
| **Parallel** | STT→Translate→Review→TTS chạy song song với Blur branch |
| **Config Snapshot** | Snapshot `config.yaml` per job → resume không mất config |
| **Re-render** | Thay subtitle → chỉ chạy lại TTS→Compose→Metadata→Thumbnail |

---

### 3.3 📋 Pipeline Steps — 12 bước xử lý

```mermaid
graph TB
    subgraph BLOCK_DOWNLOAD["🔽 Block 1: Download & Extract"]
        S1["<b>step1_download.py</b><br/>Input: URL<br/>Output: original.mp4 + video_meta.json<br/>Tool: yt-dlp + ffprobe"]
        S2["<b>step2_extract.py</b><br/>Input: original.mp4<br/>Output: audio.wav + video_only.mp4<br/>Tool: FFmpeg"]
    end

    subgraph BLOCK_AI["🧠 Block 2: AI Processing"]
        S3["<b>step3_stt.py</b><br/>Input: audio.wav<br/>Output: transcript_zh.srt<br/>Tool: Whisper (local GPU/CPU)"]
        S4["<b>step4_translate.py</b><br/>Input: transcript_zh.srt<br/>Output: transcript_vi.srt<br/>Tool: LiteLLM + Glossary"]
        S5["<b>step4b_review.py</b><br/>Input: transcript_vi.srt<br/>Output: transcript_vi_reviewed.srt<br/>Tool: LiteLLM"]
        S6["<b>step_human_review.py</b> 👤<br/>Input: ZH + VI SRT<br/>Output: transcript_vi_human.srt<br/>Tool: $EDITOR (interactive)"]
    end

    subgraph BLOCK_AUDIO["🔊 Block 3: Audio Generation"]
        S7["<b>step5_tts.py</b><br/>Input: VI SRT + config<br/>Output: voiceover_vi.wav<br/>Tool: Edge-TTS + FFmpeg<br/>Modes: uniform / adaptive"]
    end

    subgraph BLOCK_BLUR["🎭 Block 4: Blur Processing"]
        S8["<b>step_blur_preview.py</b> 👤<br/>Input: video + blur_regions<br/>Output: preview frames<br/>Tool: FFmpeg + OCR (interactive)"]
        S9["<b>step6_blur.py</b><br/>Input: video + regions<br/>Output: video_blurred.mp4<br/>Tool: FFmpeg boxblur / subtitle_overlay<br/>+ RapidOCR auto-detect"]
    end

    subgraph BLOCK_OUTPUT["🎞️ Block 5: Compose & Output"]
        S10["<b>step7_compose.py</b><br/>Input: blurred video + audio + SRT<br/>Output: final.mp4<br/>Layers: subtitle + watermark + BGM + sticker<br/>Tool: FFmpeg complex filter"]
        S11["<b>step8_metadata.py</b><br/>Input: final.mp4 + video_meta<br/>Output: output/final.mp4 + metadata<br/>Tool: LiteLLM + FFmpeg"]
        S12["<b>step_thumbnail.py</b><br/>Input: video + title + logo<br/>Output: thumbnail.jpg<br/>Tool: Pillow + FFmpeg"]
    end

    S1 --> S2
    S2 --> S3
    S2 --> S8
    S3 --> S4
    S4 --> S5
    S5 --> S6
    S6 --> S7
    S8 --> S9
    S7 --> S10
    S9 --> S10
    S10 --> S11
    S11 --> S12
```

---

### 3.4 🔧 Utilities — Thư viện tiện ích

```mermaid
graph TB
    subgraph AI_UTILS["🧠 AI & Language"]
        LLM["<b>llm_client.py</b><br/>LiteLLM wrapper<br/>Multi-provider, retry,<br/>fallback, cost tracking"]
        GLOSSARY["<b>glossary.py</b><br/>Load glossary.json<br/>Filter by category<br/>Format for prompts"]
        VALIDATOR["<b>translation_validator.py</b><br/>Validate line count,<br/>glossary terms, quality"]
    end

    subgraph MEDIA_UTILS["🎬 Media Processing"]
        FFMPEG["<b>ffmpeg_utils.py</b><br/>get_duration, get_video_info,<br/>extract_frame, run_ffmpeg"]
        DEVICE["<b>device.py</b><br/>Auto-detect GPU:<br/>CUDA / MPS / CPU<br/>resolve_video_encoder()"]
        OCR["<b>ocr_utils.py</b><br/>RapidOCR auto-detect<br/>subtitle regions<br/>→ blur_regions.json"]
    end

    subgraph SUBTITLE_UTILS["📝 Subtitle Engine"]
        SRT["<b>srt_utils.py</b><br/>parse_srt, write_srt,<br/>split_srt_to_words"]
        ASS["<b>ass_utils.py</b><br/>SRT → ASS conversion<br/>Default + overlay styles"]
        ASS_CARD["<b>ass_card.py</b><br/>Card-style subtitle<br/>Rounded rect + bold text<br/>TikTok/Shorts style"]
    end

    subgraph INFRA_UTILS["🏗️ Infrastructure"]
        THUMB["<b>thumbnail_utils.py</b><br/>Pillow thumbnail gen<br/>Text + logo + gradient"]
        ANALYTICS["<b>analytics_db.py</b><br/>SQLite: jobs, steps,<br/>llm_calls tables"]
        METRICS["<b>metrics.py</b><br/>JobMetrics collector<br/>Step timing + LLM cost"]
        LOGGER["<b>logger.py</b><br/>Rich console + file logging"]
        FILES["<b>file_utils.py</b><br/>create_job_dir, cleanup,<br/>ensure_dir"]
    end

    subgraph DIAG_UTILS["🔍 Diagnostics"]
        BLUR_DIAG["<b>blur_subtitle_diagnostic.py</b><br/>Debug blur issues"]
        BLUR_VIS["<b>blur_subtitle_visualizer.py</b><br/>Visualize blur regions"]
    end
```

| Nhóm | Files | Chức năng chính |
|------|-------|----------------|
| **AI & Language** | `llm_client`, `glossary`, `translation_validator` | Gọi LLM, quản lý thuật ngữ, kiểm tra chất lượng dịch |
| **Media Processing** | `ffmpeg_utils`, `device`, `ocr_utils` | Xử lý video/audio, detect GPU, OCR phụ đề |
| **Subtitle Engine** | `srt_utils`, `ass_utils`, `ass_card` | Parse/write SRT, convert ASS, card subtitle style |
| **Infrastructure** | `thumbnail_utils`, `analytics_db`, `metrics`, `logger`, `file_utils` | Thumbnail, analytics, logging, quản lý file |
| **Diagnostics** | `blur_subtitle_diagnostic`, `blur_subtitle_visualizer` | Debug & visualize blur regions |

---

### 3.5 ☁️ External Dependencies — Dịch vụ bên ngoài

```mermaid
graph LR
    subgraph LOCAL["🖥️ Local (chạy trên máy)"]
        WHISPER["<b>OpenAI Whisper</b><br/>STT model<br/>GPU: CUDA / MPS / CPU"]
        FFMPEG_BIN["<b>FFmpeg + FFprobe</b><br/>Video/audio processing"]
        SQLITE["<b>SQLite</b><br/>Analytics database"]
        PILLOW["<b>Pillow</b><br/>Thumbnail generation"]
        RAPID_OCR["<b>RapidOCR</b><br/>Subtitle detection"]
    end

    subgraph CLOUD["☁️ Cloud APIs"]
        EDGE_TTS["<b>Edge-TTS</b><br/>Microsoft TTS<br/>Vietnamese voices"]
        LLM_API["<b>LLM APIs</b><br/>OpenAI / MiniMax /<br/>Anthropic / Gemini /<br/>Groq / Mistral"]
        YT_DLP["<b>yt-dlp</b><br/>Download from<br/>YouTube / Douyin /<br/>Xiaohongshu"]
    end
```

---

### 3.6 📦 Data Flow — Luồng dữ liệu

```mermaid
flowchart LR
    URL["🔗 Video URL"] --> S1["original.mp4"]
    S1 --> S2A["audio.wav"]
    S1 --> S2B["video_only.mp4"]

    S2A --> S3["transcript_zh.srt"]
    S3 --> S4["transcript_vi.srt"]
    S4 --> S5["transcript_vi_reviewed.srt"]
    S5 --> S6["transcript_vi_human.srt"]
    S6 --> S7["voiceover_vi.wav"]

    S2B --> S9["video_blurred.mp4"]

    S7 --> S10["final.mp4"]
    S9 --> S10
    S6 --> S10

    S10 --> S11["output/final.mp4<br/>+ metadata"]
    S11 --> S12["thumbnail.jpg"]

    GLOSSARY["glossary.json"] -.-> S4
    BLUR_REG["blur_regions.json"] -.-> S9
    LOGO["logo.png"] -.-> S10
    BGM["bgm/*.mp3"] -.-> S10
    STICKER["stickers/*"] -.-> S10

    style URL fill:#e3f2fd,stroke:#1976d2
    style S10 fill:#e8f5e9,stroke:#388e3c
    style S11 fill:#e8f5e9,stroke:#388e3c
    style S12 fill:#e8f5e9,stroke:#388e3c
```

---

### 3.7 📂 Cấu trúc thư mục

```
mmo-duplicate-video-flow/
├── 📄 config.yaml              ← Cấu hình toàn bộ pipeline
├── 📄 .env                     ← API keys (secret)
├── 📄 glossary.json            ← Thuật ngữ Trung-Việt
├── 📄 blur_regions.json        ← Vùng blur thủ công
├── 🖼️ logo.png                 ← Watermark logo
├── 🎵 bgm/                     ← Thư viện nhạc nền
├── 🏷️ stickers/                ← Thư viện sticker
│
├── src/
│   ├── main.py                 ← 🚪 CLI entry point
│   ├── cli_args.py             ← 🚪 12 flag groups
│   ├── config.py               ← 🚪 Config loader (17 dataclasses)
│   ├── models.py               ← ⚙️ Data models (Segment, VideoMeta, PipelineState)
│   ├── pipeline.py             ← ⚙️ ⭐ Orchestrator (checkpoint, parallel, resume)
│   │
│   ├── steps/                  ← 📋 12 Pipeline Steps
│   │   ├── step1_download.py       ← 🔽 yt-dlp download
│   │   ├── step2_extract.py        ← 🔽 FFmpeg tách audio/video
│   │   ├── step3_stt.py            ← 🧠 Whisper transcribe
│   │   ├── step4_translate.py      ← 🧠 LLM dịch (topic + glossary + retry)
│   │   ├── step4b_review.py        ← 🧠 LLM chỉnh văn phong
│   │   ├── step_human_review.py    ← 👤 Interactive review
│   │   ├── step5_tts.py            ← 🔊 Edge-TTS (uniform/adaptive)
│   │   ├── step_blur_preview.py    ← 👤 Preview blur
│   │   ├── step6_blur.py           ← 🎭 Blur subtitle (OCR/manual)
│   │   ├── step7_compose.py        ← 🎞️ FFmpeg compose (5 layers)
│   │   ├── step8_metadata.py       ← 📦 Metadata + copy output
│   │   └── step_thumbnail.py       ← 🖼️ Pillow thumbnail
│   │
│   ├── utils/                  ← 🔧 Utilities
│   │   ├── llm_client.py           ← 🧠 LiteLLM multi-provider wrapper
│   │   ├── glossary.py             ← 🧠 Glossary loader
│   │   ├── translation_validator.py← 🧠 Validate translations
│   │   ├── ffmpeg_utils.py         ← 🎬 FFmpeg/FFprobe wrapper
│   │   ├── device.py               ← 🎬 GPU auto-detect
│   │   ├── ocr_utils.py            ← 🎬 RapidOCR wrapper
│   │   ├── srt_utils.py            ← 📝 SRT parse/write/split
│   │   ├── ass_utils.py            ← 📝 ASS subtitle generator
│   │   ├── ass_card.py             ← 📝 Card-style subtitle
│   │   ├── thumbnail_utils.py      ← 🖼️ Pillow thumbnail
│   │   ├── analytics_db.py         ← 📊 SQLite analytics
│   │   ├── metrics.py              ← 📊 Job metrics collector
│   │   ├── logger.py               ← 🏗️ Rich console logger
│   │   └── file_utils.py           ← 🏗️ Job dir management
│   │
│   └── commands/               ← 📊 CLI Commands
│       └── stats.py                ← Dashboard + export + detail
│
├── temp/                       ← Thư mục tạm (per-job)
│   └── <job-id>/
│       ├── original.mp4
│       ├── audio.wav
│       ├── video_only.mp4
│       ├── transcript_zh.srt
│       ├── transcript_vi.srt
│       ├── voiceover_vi.wav
│       ├── video_blurred.mp4
│       ├── final.mp4
│       ├── state.json          ← Checkpoint
│       └── config_snapshot.yaml← Config snapshot
│
├── output/                     ← Kết quả cuối cùng
│   └── <video-title>/
│       ├── final.mp4
│       ├── thumbnail.jpg
│       └── metadata.json
│
└── analytics.db                ← SQLite analytics database
```

---

## 4. Bảng tóm tắt các khối chức năng

| # | Khối | Files | Chức năng | Phụ thuộc chính |
|---|------|-------|-----------|-----------------|
| 1 | **Entry Layer** | `main.py`, `cli_args.py`, `config.py` | Parse CLI, load config, dispatch commands | argparse, pyyaml, python-dotenv |
| 2 | **Pipeline Core** | `pipeline.py`, `models.py` | Điều phối 12 steps, checkpoint/resume, parallel | Tất cả steps + utils |
| 3 | **Download & Extract** | `step1_download.py`, `step2_extract.py` | Tải video, tách audio/video | yt-dlp, FFmpeg |
| 4 | **AI Processing** | `step3_stt.py`, `step4_translate.py`, `step4b_review.py`, `step_human_review.py` | STT, dịch thuật, review | Whisper, LiteLLM, glossary |
| 5 | **Audio Generation** | `step5_tts.py` | Text-to-speech tiếng Việt | Edge-TTS, FFmpeg |
| 6 | **Blur Processing** | `step6_blur.py`, `step_blur_preview.py` | Blur phụ đề gốc (OCR/manual) | FFmpeg, RapidOCR |
| 7 | **Compose & Output** | `step7_compose.py`, `step8_metadata.py`, `step_thumbnail.py` | Ghép video final, metadata, thumbnail | FFmpeg, Pillow, LiteLLM |
| 8 | **AI Utilities** | `llm_client.py`, `glossary.py`, `translation_validator.py` | LLM wrapper, thuật ngữ, kiểm tra chất lượng | LiteLLM |
| 9 | **Media Utilities** | `ffmpeg_utils.py`, `device.py`, `ocr_utils.py` | FFmpeg wrapper, GPU detect, OCR | FFmpeg, RapidOCR |
| 10 | **Subtitle Engine** | `srt_utils.py`, `ass_utils.py`, `ass_card.py` | Parse/write/convert subtitle | pysrt |
| 11 | **Infrastructure** | `analytics_db.py`, `metrics.py`, `logger.py`, `file_utils.py`, `thumbnail_utils.py` | Analytics, logging, file management | SQLite, Rich, Pillow |
| 12 | **CLI Commands** | `commands/stats.py` | Dashboard analytics, export | Rich tables |

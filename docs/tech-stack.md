# 🛠️ Tech Stack — Video Dub Pipeline

> Danh sách đầy đủ các công nghệ, thư viện và dịch vụ được sử dụng trong dự án.

---

## Bảng tổng quan

| # | Công nghệ | Phiên bản tối thiểu | Vai trò | Bắt buộc | Link |
|---|-----------|---------------------|---------|:---------:|------|
| 1 | Python | ≥ 3.10 | Ngôn ngữ chính | ✅ | [python.org](https://www.python.org/) |
| 2 | FFmpeg / FFprobe | ≥ 5.0 | Xử lý video & audio | ✅ | [ffmpeg.org](https://ffmpeg.org/) |
| 3 | OpenAI Whisper | ≥ 20231117 | Nhận dạng giọng nói (STT) | ✅ | [github.com/openai/whisper](https://github.com/openai/whisper) |
| 4 | LiteLLM | ≥ 1.40 | Gọi LLM đa nhà cung cấp | ✅ | [github.com/BerriAI/litellm](https://github.com/BerriAI/litellm) |
| 5 | Edge-TTS | ≥ 6.1 | Text-to-Speech tiếng Việt | ✅ | [github.com/rany2/edge-tts](https://github.com/rany2/edge-tts) |
| 6 | yt-dlp | ≥ 2024.0 | Tải video từ URL | ✅ | [github.com/yt-dlp/yt-dlp](https://github.com/yt-dlp/yt-dlp) |
| 7 | pysrt | ≥ 1.1 | Parse & ghi file SRT | ✅ | [pypi.org/project/pysrt](https://pypi.org/project/pysrt/) |
| 8 | pydub | ≥ 0.25 | Xử lý audio (cắt, ghép) | ✅ | [pypi.org/project/pydub](https://pypi.org/project/pydub/) |
| 9 | Rich | ≥ 13.0 | Console UI, logging, bảng | ✅ | [github.com/Textualize/rich](https://github.com/Textualize/rich) |
| 10 | PyYAML | ≥ 6.0 | Đọc file cấu hình YAML | ✅ | [pypi.org/project/PyYAML](https://pypi.org/project/PyYAML/) |
| 11 | python-dotenv | ≥ 1.0 | Đọc biến môi trường `.env` | ✅ | [pypi.org/project/python-dotenv](https://pypi.org/project/python-dotenv/) |
| 12 | chardet | ≥ 3.0.2 | Phát hiện encoding ký tự | ✅ | [pypi.org/project/chardet](https://pypi.org/project/chardet/) |
| 13 | Pillow | — | Tạo thumbnail, xử lý ảnh | ✅¹ | [pypi.org/project/Pillow](https://pypi.org/project/Pillow/) |
| 14 | OpenCV | — | Blur video, xử lý frame | ✅¹ | [pypi.org/project/opencv-python](https://pypi.org/project/opencv-python/) |
| 15 | NumPy | — | Xử lý mảng số (hỗ trợ Whisper, OpenCV) | ✅¹ | [numpy.org](https://numpy.org/) |
| 16 | RapidOCR | ≥ 1.3 | Tự động phát hiện phụ đề gốc (OCR) | ❌ | [github.com/RapidAI/RapidOCR](https://github.com/RapidAI/RapidOCR) |
| 17 | SQLite | — | Cơ sở dữ liệu analytics | ✅² | [sqlite.org](https://sqlite.org/) |

> ¹ Dependency gián tiếp — được cài qua Whisper hoặc hệ thống  
> ² Thư viện chuẩn Python (`sqlite3`), không cần cài thêm

---

## Chi tiết theo nhóm chức năng

### 1. 🐍 Ngôn ngữ & Runtime

| Công nghệ | Chi tiết |
|-----------|----------|
| **Python** | Phiên bản ≥ 3.10 (khuyến nghị 3.12). Toàn bộ pipeline viết bằng Python. |
| **uv** | Package manager hiện đại, nhanh hơn pip. Khuyến nghị sử dụng thay pip. |

---

### 2. 🧠 AI/ML — Nhận dạng giọng nói (STT)

| Công nghệ | Chi tiết |
|-----------|----------|
| **OpenAI Whisper** | Mô hình STT chạy local. Hỗ trợ các kích thước: `tiny`, `base`, `small`, `medium`, `large-v3`. |
| | **GPU**: CUDA (NVIDIA), MPS (Apple Silicon), hoặc CPU. |
| | **Ngôn ngữ**: Phát hiện & chuyển đổi tiếng Trung (`zh`) sang text. |
| | **Output**: File SRT tiếng Trung với timestamp chính xác. |

---

### 3. 🌐 AI/ML — Dịch thuật (LLM)

| Công nghệ | Chi tiết |
|-----------|----------|
| **LiteLLM** | Wrapper thống nhất gọi API nhiều nhà cung cấp LLM qua 1 interface duy nhất. |
| | Hỗ trợ: retry, fallback model, cost tracking, timeout. |

**Các LLM provider được hỗ trợ:**

| Provider | Ví dụ model | Ghi chú |
|----------|-------------|---------|
| OpenAI | `gpt-4o-mini` | Qua OpenAI API |
| MiniMax | `MiniMax-M2.5` | Qua OpenAI-compatible API (`api.minimax.io`) |
| Anthropic | `claude-haiku` | Có thể dùng làm fallback model |
| Google Gemini | `gemini-pro` | Qua Gemini API |
| Groq | `llama-3` | LLM inference nhanh |
| Mistral | `mistral-large` | Qua Mistral API |

> Cấu hình model trong `config.yaml` → mục `llm` và `translation`.

---

### 4. 🔊 AI/ML — Text-to-Speech (TTS)

| Công nghệ | Chi tiết |
|-----------|----------|
| **Edge-TTS** | Dịch vụ TTS miễn phí của Microsoft (qua Edge browser API). |
| | **Giọng mặc định**: `vi-VN-HoaiMyNeural` (tiếng Việt nữ). |
| | **Tùy chỉnh**: rate, pitch, volume per-segment. |
| | **Chế độ**: `uniform` (tốc độ đều) hoặc `adaptive` (tốc độ theo segment). |

---

### 5. 🔍 AI/ML — OCR (Nhận dạng ký tự)

| Công nghệ | Chi tiết |
|-----------|----------|
| **RapidOCR** (`rapidocr-onnxruntime`) | **Optional** — Tự động phát hiện vùng phụ đề tiếng Trung trên video. |
| | Dùng ONNX Runtime, không cần GPU. |
| | Output: `blur_regions.json` cho bước blur. |
| | Cài: `uv pip install -e ".[ocr]"` |

---

### 6. 🎬 Xử lý Video & Audio

| Công nghệ | Chi tiết |
|-----------|----------|
| **FFmpeg** | Công cụ nền tảng cho mọi xử lý video/audio: tách, ghép, blur, encode, watermark, BGM, sticker overlay. |
| **FFprobe** | Truy xuất metadata video (duration, resolution, codec, fps). |
| **OpenCV** (`cv2`) | Xử lý frame video: blur subtitle regions, preview blur. |
| **pydub** | Xử lý audio Python: cắt, ghép, điều chỉnh volume. |

**Codec & Encoder được hỗ trợ:**

| Loại | Giá trị mặc định | Tùy chọn |
|------|-------------------|----------|
| Video codec | `libx264` | H.264, có thể dùng HW accel (VideoToolbox, NVENC) |
| Audio codec | `aac` | AAC @ 192kbps |
| Container | `mp4` | — |

---

### 7. 🖼️ Xử lý ảnh

| Công nghệ | Chi tiết |
|-----------|----------|
| **Pillow** (PIL) | Tạo thumbnail tự động: chọn frame tốt nhất, thêm text overlay, logo, gradient. |
| | Hỗ trợ các platform: landscape (1280×720), portrait (1080×1920), square (1080×1080). |

---

### 8. 📝 Subtitle Engine

| Công nghệ | Chi tiết |
|-----------|----------|
| **pysrt** | Parse & ghi file SRT (SubRip). Xử lý timestamp, text encoding. |
| **ASS format** | Render phụ đề nâng cao: custom font, color, outline, positioning. |
| | Hai style: `default` (classic) và `card` (TikTok/Shorts — nền trắng bo tròn + chữ đen đậm). |
| | Engine tự viết: `ass_utils.py` (SRT→ASS) + `ass_card.py` (card style). |

---

### 9. 💻 CLI & Giao diện

| Công nghệ | Chi tiết |
|-----------|----------|
| **argparse** | Thư viện chuẩn Python — parse 12 nhóm CLI flags + 7 commands. |
| **Rich** | Console đẹp: bảng, progress bar, spinner, panel, syntax highlighting, logging có màu. |

**7 CLI commands:**

| Command | Chức năng |
|---------|----------|
| `run` | Chạy full pipeline từ URL |
| `resume` | Tiếp tục job từ checkpoint |
| `re-render` | Re-render video với subtitle mới |
| `config` | Hiển thị cấu hình hiện tại |
| `blur-init` | Tạo template `blur_regions.json` |
| `ocr-detect` | Chạy OCR phát hiện vùng phụ đề |
| `stats` | Dashboard analytics |

---

### 10. ⚙️ Cấu hình & Môi trường

| Công nghệ | Chi tiết |
|-----------|----------|
| **PyYAML** | Đọc `config.yaml` — file cấu hình chính với 17 nhóm config (dataclass). |
| **python-dotenv** | Đọc file `.env` chứa API keys (OPENAI_API_KEY, ANTHROPIC_API_KEY, ...). |
| **chardet** | Phát hiện encoding ký tự khi đọc file subtitle. |

---

### 11. 📊 Dữ liệu & Analytics

| Công nghệ | Chi tiết |
|-----------|----------|
| **SQLite3** | Lưu analytics: jobs, steps, llm_calls. File `analytics.db` tại root project. |
| **NumPy** | Xử lý mảng số — hỗ trợ Whisper inference, OpenCV frame processing. |

---

### 12. ☁️ Dịch vụ Cloud & API bên ngoài

| Dịch vụ | Vai trò | Ghi chú |
|---------|---------|---------|
| **LLM APIs** (OpenAI, MiniMax, Anthropic, Gemini, Groq, Mistral) | Dịch thuật, review văn phong, tạo metadata | Qua LiteLLM wrapper |
| **Microsoft Edge-TTS** | Tạo giọng thuyết minh tiếng Việt | Miễn phí, không cần API key |
| **Video platforms** (YouTube, Douyin, Xiaohongshu, ...) | Nguồn video đầu vào | Qua yt-dlp |

---

### 13. 🔧 Thư viện chuẩn Python (stdlib)

Các module stdlib được sử dụng nhiều trong dự án:

| Module | Vai trò |
|--------|---------|
| `asyncio` | Async I/O cho Edge-TTS |
| `concurrent.futures` | Chạy song song STT + Blur branches |
| `sqlite3` | Kết nối SQLite analytics |
| `subprocess` | Gọi FFmpeg, FFprobe |
| `json` | Đọc/ghi glossary, metadata, blur_regions |
| `pathlib` | Quản lý đường dẫn file |
| `logging` | Hệ thống logging (kết hợp Rich) |
| `argparse` | Parse CLI arguments |
| `dataclasses` | 17 config dataclasses + data models |
| `re` | Regex xử lý text, subtitle |
| `uuid` | Tạo job ID duy nhất |
| `statistics` | Tính toán metrics (median speed, ...) |

---

## Sơ đồ tổng quan công nghệ

```
┌─────────────────────────────────────────────────────────────┐
│                    VIDEO DUB PIPELINE                        │
├──────────┬──────────┬──────────┬──────────┬─────────────────┤
│ Download │ AI/ML    │ Audio    │ Video    │ Output          │
├──────────┼──────────┼──────────┼──────────┼─────────────────┤
│ yt-dlp   │ Whisper  │ Edge-TTS │ FFmpeg   │ FFmpeg compose  │
│          │ LiteLLM  │ pydub    │ OpenCV   │ Pillow thumbnail│
│          │ RapidOCR │          │          │ SQLite analytics│
├──────────┴──────────┴──────────┴──────────┴─────────────────┤
│              Python 3.10+ │ Rich CLI │ PyYAML               │
└─────────────────────────────────────────────────────────────┘
         ▼                    ▼                    ▼
   ☁️ LLM APIs        ☁️ Edge-TTS API      📹 Video Platforms
  (OpenAI/MiniMax/    (Microsoft)          (YouTube/Douyin/
   Anthropic/Gemini)                        Xiaohongshu)
```

---

## Yêu cầu cài đặt

### Bắt buộc

```bash
# Python 3.10+ và FFmpeg
python --version   # >= 3.10
ffmpeg -version    # >= 5.0

# Cài dependencies
uv pip install -e .
```

### Tùy chọn (Optional)

```bash
# OCR — tự động phát hiện vùng phụ đề
uv pip install -e ".[ocr]"
```

### API Keys (file `.env`)

```env
OPENAI_API_KEY=sk-...
# Hoặc provider khác:
ANTHROPIC_API_KEY=...
GEMINI_API_KEY=...
```

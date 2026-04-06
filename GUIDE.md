# 📖 Hướng Dẫn Sử Dụng — Video Dub Pipeline

> Hướng dẫn từng bước dành cho người mới bắt đầu. Nếu bạn cần tra cứu CLI flags hoặc config chi tiết, xem [README.md](README.md).

---

## Mục lục

- [Giới thiệu](#-giới-thiệu)
- [Cài đặt từng bước](#-cài-đặt-từng-bước)
- [Dub video đầu tiên](#-dub-video-đầu-tiên)
- [Các kịch bản phổ biến](#-các-kịch-bản-phổ-biến)
- [Tùy chỉnh chất lượng](#-tùy-chỉnh-chất-lượng)
- [Xử lý lỗi thường gặp](#-xử-lý-lỗi-thường-gặp)
- [Mẹo và Best Practices](#-mẹo-và-best-practices)
- [Câu hỏi thường gặp (FAQ)](#-câu-hỏi-thường-gặp-faq)

---

## 🎯 Giới thiệu

### Tool này làm gì?

Video Dub Pipeline là công cụ dòng lệnh (CLI) giúp bạn **tự động chuyển đổi video tiếng Trung sang tiếng Việt**. Bạn chỉ cần cung cấp link video (YouTube, Douyin, Xiaohongshu, hoặc link trực tiếp), tool sẽ tự động:

1. Tải video về máy
2. Nhận dạng lời nói tiếng Trung trong video
3. Dịch sang tiếng Việt
4. Tạo giọng đọc tiếng Việt
5. Xóa/che phụ đề gốc tiếng Trung
6. Ghép tất cả lại thành video hoàn chỉnh với phụ đề tiếng Việt

### Quy trình tổng quan

```
Link video → Tải về → Nhận dạng giọng nói → Dịch → Tạo giọng đọc
                                                         ↓
                         Video hoàn chỉnh ← Ghép video ← Che phụ đề gốc
```

Toàn bộ quá trình chạy **tự động**, bạn chỉ cần gõ một lệnh và đợi kết quả.

### Cần chuẩn bị gì?

| Yêu cầu | Chi tiết |
|----------|----------|
| **Máy tính** | macOS (Apple Silicon tốt nhất) hoặc Linux |
| **Kết nối internet** | Cần để tải video và gọi API dịch thuật |
| **API key** | Tài khoản OpenAI, MiniMax, hoặc LLM provider khác (có phí) |
| **Dung lượng ổ cứng** | ~5GB cho phần mềm + dung lượng tùy theo video |

> 💡 **Chi phí API**: Dịch 1 video ~5 phút tốn khoảng $0.01–$0.05 tùy model LLM bạn chọn.

---

## 🔧 Cài đặt từng bước

### Bước 1: Cài công cụ quản lý gói

**macOS** — Cài Homebrew (nếu chưa có):

```bash
# Kiểm tra đã có Homebrew chưa
brew --version

# Nếu chưa có, cài Homebrew:
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

**Linux (Ubuntu/Debian)** — Cập nhật apt:

```bash
sudo apt update && sudo apt upgrade -y
```

### Bước 2: Cài Python 3.12

**macOS:**

```bash
brew install python@3.12
```

**Linux:**

```bash
sudo apt install python3.12 python3.12-venv -y
```

Kiểm tra phiên bản:

```bash
python3.12 --version
# Kết quả mong đợi: Python 3.12.x
```

### Bước 3: Cài uv (trình quản lý gói Python nhanh)

```bash
# macOS
brew install uv

# Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Kiểm tra:

```bash
uv --version
```

> 💡 `uv` nhanh hơn `pip` nhiều lần. Nếu không muốn cài `uv`, bạn có thể dùng `pip` thay thế (xem ghi chú ở cuối bước 5).

### Bước 4: Cài ffmpeg

**macOS:**

```bash
brew install ffmpeg
```

**Linux:**

```bash
sudo apt install ffmpeg -y
```

Kiểm tra:

```bash
ffmpeg -version
# Cần version >= 5.0
```

### Bước 5: Tải project và cài dependencies

```bash
# Tải project (hoặc clone từ git)
cd ~/Desktop  # hoặc thư mục bạn muốn
git clone <url-project> mmo-duplicate-video-flow
cd mmo-duplicate-video-flow

# Tạo môi trường ảo (virtual environment)
uv venv --python 3.12 .venv

# Kích hoạt môi trường ảo
source .venv/bin/activate

# Cài tất cả thư viện cần thiết
uv pip install -e .

# (Tùy chọn) Cài thêm OCR để tự phát hiện phụ đề tiếng Trung
uv pip install -e ".[ocr]"
```

> 📝 **Dùng pip thay uv**: `python3.12 -m venv .venv && source .venv/bin/activate && pip install -e .`

⚠️ **Quan trọng**: Mỗi lần mở terminal mới, bạn cần kích hoạt lại môi trường ảo:

```bash
cd mmo-duplicate-video-flow
source .venv/bin/activate
```

Khi đã kích hoạt, prompt terminal sẽ hiển thị `(.venv)` ở đầu dòng.

### Bước 6: Lấy API key

Tool cần API key từ nhà cung cấp LLM (mô hình ngôn ngữ lớn) để dịch thuật. Dưới đây là hướng dẫn cho 2 lựa chọn phổ biến:

**Lựa chọn 1: MiniMax (khuyến nghị — rẻ, tốt cho tiếng Trung→Việt)**

1. Truy cập [https://www.minimax.io](https://www.minimax.io)
2. Đăng ký tài khoản
3. Vào trang API Keys → tạo key mới
4. Copy key (dạng `sk-...`)

**Lựa chọn 2: OpenAI**

1. Truy cập [https://platform.openai.com](https://platform.openai.com)
2. Đăng ký tài khoản → nạp credit (tối thiểu $5)
3. Vào API keys → Create new secret key
4. Copy key (dạng `sk-...`)

### Bước 7: Cấu hình API key

```bash
# Tạo file .env từ template
cp .env.example .env

# Mở file .env bằng trình soạn thảo
nano .env
```

Trong file `.env`, sửa dòng `OPENAI_API_KEY`:

```
OPENAI_API_KEY=sk-key-thật-của-bạn-ở-đây
```

Lưu file và thoát (`Ctrl+O` → `Enter` → `Ctrl+X` trong nano).

> ⚠️ **Bảo mật**: Không chia sẻ API key với ai. Không commit file `.env` lên git (file đã được gitignore sẵn).

**Nếu dùng MiniMax**, cần sửa thêm `config.yaml`:

```bash
nano config.yaml
```

Đảm bảo phần `llm:` và `translation:` có dạng:

```yaml
llm:
  model: "openai/MiniMax-M2.5"
  api_base: "https://api.minimax.io/v1"

translation:
  model: "openai/MiniMax-M2.5"
```

### Bước 8: Kiểm tra cài đặt

```bash
python -m src.main config --show
```

Nếu thấy bảng hiển thị các settings (LLM Model, STT Model, TTS Voice, ...) thì bạn đã cài đặt thành công! ✅

Nếu thấy lỗi `OPENAI_API_KEY is not set`, hãy kiểm tra lại file `.env`.

---

## 🚀 Dub video đầu tiên

### Bước 1: Kích hoạt môi trường

```bash
cd mmo-duplicate-video-flow
source .venv/bin/activate
```

### Bước 2: Chạy pipeline

```bash
python -m src.main run "URL-VIDEO-CỦA-BẠN" --verbose
```

Thay `URL-VIDEO-CỦA-BẠN` bằng link video thực tế. Ví dụ:

```bash
# Video test (link trực tiếp)
python -m src.main run "http://103.126.161.214:8001/videos/9a1c78bd-a777-4cd0-a468-79c968894a99" --verbose

# Video YouTube
python -m src.main run "https://youtube.com/watch?v=xxx" --verbose
```

> 💡 Thêm `--verbose` để xem chi tiết từng bước đang chạy. Bỏ đi nếu muốn gọn hơn.

### Bước 3: Theo dõi tiến trình

Pipeline sẽ chạy qua 12 bước tự động. Bạn sẽ thấy output dạng:

```
Starting new job: abc12345
Step: download ✅ (3.2s)
Step: extract ✅ (1.5s)
Step: stt ✅ (45.3s)          ← Nhận dạng giọng nói (bước chậm nhất)
Step: translate ✅ (8.1s)      ← Dịch sang tiếng Việt
Step: review ✅ (6.2s)         ← Kiểm tra văn phong
Step: human_review ✅ (0.0s)   ← Bỏ qua (chưa bật)
Step: tts ✅ (12.4s)           ← Tạo giọng đọc
Step: blur_preview ✅ (0.0s)   ← Bỏ qua (chưa bật)
Step: blur ✅ (0.1s)           ← Che phụ đề gốc
Step: compose ✅ (15.6s)       ← Ghép video cuối cùng
Step: metadata ✅ (2.3s)       ← Tạo metadata
Step: thumbnail ✅ (1.8s)      ← Tạo ảnh thumbnail
Pipeline completed successfully! 🎉
```

### Bước 4: Tìm video output

Video đã dub nằm trong thư mục `output/`:

```bash
ls output/
# Kết quả ví dụ:
# Tiêu_đề_tiếng_Việt.mp4
# Tiêu_đề_tiếng_Việt_thumb_landscape.jpg
```

Mở video để xem kết quả:

```bash
# macOS
open output/*.mp4

# Linux
xdg-open output/*.mp4
```

### Hiểu cấu trúc output

| File | Mô tả |
|------|--------|
| `output/<tên>.mp4` | Video đã dub tiếng Việt (sản phẩm cuối cùng) |
| `output/<tên>_thumb_landscape.jpg` | Thumbnail 1280×720 (cho YouTube) |
| `temp/<job-id>/` | Thư mục chứa file trung gian (tự xóa nếu thành công) |

> 💡 Nếu muốn giữ lại file trung gian (để debug), thêm `--keep-temp` khi chạy.

---

## 📚 Các kịch bản phổ biến

### Kịch bản 1: Dub video cơ bản

Cách đơn giản nhất — chỉ cần 1 lệnh:

```bash
python -m src.main run "https://youtube.com/watch?v=xxx"
```

Kết quả: Video tiếng Việt với phụ đề, giọng đọc nữ mặc định.

### Kịch bản 2: Phụ đề đẹp + che phụ đề gốc

Dùng phụ đề kiểu TikTok (nền trắng bo tròn, chữ đen đậm) và tự động phát hiện + che phụ đề tiếng Trung trong video:

```bash
python -m src.main run "https://..." \
  --subtitle-style card \
  --blur-regions auto
```

Giải thích:
- `--subtitle-style card` → Phụ đề kiểu card (đẹp, dễ đọc)
- `--blur-regions auto` → Tự phát hiện phụ đề Trung bằng OCR và che lại

> ⚠️ Cần cài OCR engine: `uv pip install -e ".[ocr]"` (chạy 1 lần duy nhất)

Nếu auto-OCR không hoạt động tốt, dùng file blur thủ công:

```bash
# Dùng file blur_regions.json mặc định (đã có sẵn, che phụ đề vùng dưới video)
python -m src.main run "https://..." \
  --subtitle-style card \
  --blur-regions default
```

### Kịch bản 3: Thêm nhạc nền + sticker

```bash
python -m src.main run "https://..." \
  --bgm m01.wav \
  --sticker cat-meme
```

Giải thích:
- `--bgm m01.wav` → Chọn nhạc nền từ thư mục `bgm/` (có sẵn m01–m09)
- `--sticker cat-meme` → Chèn sticker từ thư mục `stickers/cat-meme/`

Xem danh sách nhạc nền có sẵn:

```bash
ls bgm/
# m01.wav  m02.wav  m03.wav  ...  m09.wav
```

Xem danh sách sticker:

```bash
ls stickers/
# cat-meme/
```

> 💡 Để thêm nhạc nền mới: copy file `.wav` hoặc `.mp3` vào thư mục `bgm/`. Để thêm sticker: tạo subfolder trong `stickers/` và đặt các file ảnh `.png` vào.

### Kịch bản 4: Đổi giọng đọc

Tool có 3 preset giọng sẵn:

| Preset | Mô tả | Phù hợp cho |
|--------|--------|-------------|
| `energetic` | Giọng nữ, nhanh, hào hứng | Video review, chia sẻ mẹo |
| `clear` | Giọng nam, rõ ràng, chuyên nghiệp | Video hướng dẫn, giáo dục |
| `dramatic` | Giọng nam, chậm, trầm | Video kể chuyện, trải nghiệm |

```bash
# Giọng nữ hào hứng (mặc định)
python -m src.main run "https://..." --voice-style energetic

# Giọng nam chuyên nghiệp
python -m src.main run "https://..." --voice-style clear

# Giọng nam trầm kịch tính
python -m src.main run "https://..." --voice-style dramatic
```

Hoặc tùy chỉnh giọng chi tiết:

```bash
# Giọng nữ, nói nhanh hơn 15%, giọng cao hơn 2Hz
python -m src.main run "https://..." \
  --tts-voice vi-VN-HoaiMyNeural \
  --tts-rate "+15%" \
  --tts-pitch "+2Hz"
```

Hai giọng tiếng Việt có sẵn:
- `vi-VN-HoaiMyNeural` — Giọng nữ, miền Nam, nhẹ nhàng
- `vi-VN-NamMinhNeural` — Giọng nam, miền Bắc, trầm

### Kịch bản 5: Dub nhiều video liên tiếp

Chưa có tính năng batch tích hợp, nhưng bạn có thể dùng bash script:

```bash
# Tạo file danh sách URL
cat > urls.txt << 'EOF'
https://youtube.com/watch?v=video1
https://youtube.com/watch?v=video2
https://youtube.com/watch?v=video3
EOF

# Chạy từng video
while IFS= read -r url; do
  echo "🎬 Processing: $url"
  python -m src.main run "$url" --subtitle-style card --blur-regions auto
  echo "---"
done < urls.txt
```

> 💡 Mỗi video được lưu riêng trong `output/` với tên tiếng Việt tự động.

### Kịch bản 6: Review bản dịch trước khi xuất

Nếu bạn muốn kiểm tra và sửa bản dịch trước khi tạo video:

```bash
python -m src.main run "https://..." --human-review
```

Pipeline sẽ tạm dừng tại 2 điểm:

**Điểm dừng 1 — Sau khi dịch:** Hiển thị bảng song ngữ Trung-Việt trên terminal.

```
 📝 Translation Review
 [A] Approve — chấp nhận bản dịch
 [E] Edit   — mở editor để sửa
 [S] Skip   — bỏ qua, dùng bản gốc
```

- Nhấn `A` nếu bản dịch OK
- Nhấn `E` để mở editor và sửa những câu dịch chưa đúng
- Nhấn `S` để bỏ qua bước review

**Điểm dừng 2 — Trước khi che phụ đề:** Hiển thị ảnh preview các vùng sẽ bị che.

```
 🔍 Blur Preview
 [A] Approve — đồng ý vùng che
 [E] Edit   — sửa file blur_regions.json
 [S] Skip   — không che phụ đề
```

### Kịch bản 7: Sửa phụ đề và re-render

Sau khi pipeline hoàn thành, bạn muốn sửa lại phụ đề tiếng Việt cho chính xác hơn:

```bash
# Bước 1: Mở file phụ đề và sửa
nano temp/<job-id>/transcript_vi.srt

# Bước 2: Re-render video với phụ đề đã sửa
python -m src.main re-render --job <job-id> \
  --subtitle-file temp/<job-id>/transcript_vi.srt
```

Giải thích:
- `re-render` chỉ chạy lại 4 bước: TTS → Compose → Metadata → Thumbnail
- Tái sử dụng video đã blur — không cần chạy lại download, extract, stt, translate, blur
- Tất cả runtime flags đều hoạt động (`--bgm`, `--sticker`, `--voice-style`, v.v.)

Bạn cũng có thể dùng file phụ đề `.ass` (Advanced SubStation Alpha) nếu cần định dạng nâng cao:

```bash
python -m src.main re-render --job <job-id> \
  --subtitle-file my_custom_subtitle.ass
```

> 💡 Có thể re-render nhiều lần với các phiên bản phụ đề khác nhau cho đến khi hài lòng.

### Kịch bản kết hợp: "Full option"

Ví dụ dub video Xiaohongshu với đầy đủ tùy chọn:

```bash
python -m src.main run "https://..." \
  --subtitle-style card \
  --voice-style energetic \
  --blur-regions auto \
  --bgm m03.wav \
  --sticker cat-meme \
  --verbose
```

---

## 🎨 Tùy chỉnh chất lượng

### Chọn model nhận dạng giọng nói (Whisper)

Model Whisper quyết định **chất lượng nhận dạng tiếng Trung** từ video:

| Model | Tốc độ | Chất lượng | RAM cần | Khi nào dùng |
|-------|--------|-----------|---------|---------------|
| `tiny` | ⚡ Rất nhanh | ⭐ Thấp | ~1GB | Test nhanh |
| `base` | ⚡ Nhanh | ⭐⭐ | ~1GB | Test nhanh |
| `small` | 🔵 Trung bình | ⭐⭐⭐ | ~2GB | Máy RAM ít (8GB) |
| `medium` | 🟡 Chậm | ⭐⭐⭐⭐ | ~5GB | **Khuyến nghị** (cân bằng tốt) |
| `large-v3` | 🔴 Rất chậm | ⭐⭐⭐⭐⭐ | ~10GB | Cần chất lượng cao nhất |

```bash
# Dùng model nhỏ (nhanh, ít RAM)
python -m src.main run "https://..." --stt-model small

# Dùng model lớn nhất (chậm, chất lượng cao)
python -m src.main run "https://..." --stt-model large-v3
```

> 💡 **Apple Silicon (M1/M2/M3)**: Pipeline tự dùng GPU (MPS) để tăng tốc 3-5 lần. Model `medium` chạy tốt trên MacBook Pro 16GB.

### Chọn model dịch thuật (LLM)

Model LLM quyết định **chất lượng bản dịch tiếng Việt**:

| Provider | Model | Chi phí | Chất lượng | Ghi chú |
|----------|-------|---------|-----------|---------|
| MiniMax | `openai/MiniMax-M2.5` | 💰 Rẻ | ⭐⭐⭐⭐ | Tốt cho Trung→Việt, cần `api_base` |
| OpenAI | `openai/gpt-4o-mini` | 💰💰 | ⭐⭐⭐⭐ | Đa năng, ổn định |
| Anthropic | `anthropic/claude-3-haiku-20240307` | 💰💰 | ⭐⭐⭐⭐ | Dịch tự nhiên |
| Groq | `groq/llama3-8b-8192` | 💰 Rẻ | ⭐⭐⭐ | Nhanh, free tier |
| Ollama | `ollama/llama3` | 🆓 Miễn phí | ⭐⭐ | Chạy local, không cần internet |

Đổi model qua CLI:

```bash
python -m src.main run "https://..." --llm-model "openai/gpt-4o-mini"
```

Hoặc sửa `config.yaml`:

```yaml
llm:
  model: "openai/gpt-4o-mini"
translation:
  model: "openai/gpt-4o-mini"
```

### Tùy chỉnh phụ đề

**Kiểu phụ đề:**

```bash
# Card style (TikTok) — nền trắng, chữ đen, bo tròn (khuyến nghị)
python -m src.main run "https://..." --subtitle-style card

# Default — phụ đề truyền thống (chữ trắng, viền đen)
python -m src.main run "https://..." --subtitle-style default
```

**Cỡ chữ và font:**

```bash
python -m src.main run "https://..." \
  --subtitle-size 28 \
  --subtitle-font "Arial"
```

**Cách hiển thị:**

```bash
# Từng từ một (word-by-word highlight) — sinh động hơn
python -m src.main run "https://..." --subtitle-display word

# Cả câu một lúc — dễ đọc hơn
python -m src.main run "https://..." --subtitle-display segment
```

### Tùy chỉnh chất lượng video

```bash
# Chất lượng cao hơn (file lớn hơn)
python -m src.main run "https://..." --video-crf 18

# Chất lượng thấp hơn (file nhỏ hơn)
python -m src.main run "https://..." --video-crf 28

# Encode nhanh (chất lượng giảm nhẹ)
python -m src.main run "https://..." --video-preset fast

# Tắt GPU encoding (nếu bị lỗi codec)
python -m src.main run "https://..." --hw-accel false
```

> 💡 `--video-crf`: Số nhỏ = chất lượng cao, file lớn. Số lớn = ngược lại. Giá trị 18–23 là tối ưu cho hầu hết trường hợp.

### Thêm thuật ngữ chuyên ngành (Glossary)

Nếu video có thuật ngữ chuyên ngành (mỹ phẩm, công nghệ, ẩm thực...), bạn có thể thêm vào file `glossary.json` để dịch chính xác hơn:

```bash
nano glossary.json
```

Cấu trúc file:

```json
{
  "global": {
    "thuật ngữ Trung": "cách dịch tiếng Việt",
    "小红书": "Xiaohongshu",
    "抖音": "Douyin"
  },
  "categories": {
    "beauty": {
      "面膜": "mặt nạ dưỡng da",
      "精华液": "tinh chất"
    }
  }
}
```

- **`global`**: Thuật ngữ dùng cho mọi video
- **`categories`**: Thuật ngữ theo chủ đề — pipeline tự phát hiện chủ đề video và chọn category phù hợp

File `glossary.json` đi kèm project đã có sẵn nhiều thuật ngữ phổ biến. Bạn chỉ cần bổ sung thêm nếu cần.

---

## 🔧 Xử lý lỗi thường gặp

### Pipeline dừng giữa chừng

**Nguyên nhân**: Mất mạng, hết RAM, API lỗi, hoặc bất kỳ lý do nào.

**Cách xử lý** — Resume (tiếp tục) từ bước bị lỗi:

```bash
# Tìm job ID trong log (dạng: "Starting new job: abc12345")
# Hoặc xem trong thư mục temp/
ls temp/

# Resume
python -m src.main resume --job abc12345 --verbose
```

Pipeline sẽ tự bỏ qua các bước đã hoàn thành và chạy tiếp từ bước bị lỗi. Toàn bộ cấu hình (giọng đọc, blur, BGM, ...) được giữ nguyên từ lần chạy trước.

### Chất lượng dịch kém

**Triệu chứng**: Bản dịch tiếng Việt nghe không tự nhiên hoặc sai nghĩa.

**Cách cải thiện:**

1. **Dùng model tốt hơn**: `--llm-model "openai/gpt-4o"` (thay vì `gpt-4o-mini`)
2. **Thêm glossary**: Tạo thuật ngữ chuyên ngành trong `glossary.json`
3. **Bật human review**: `--human-review` để tự tay sửa bản dịch
4. **Thử model Whisper lớn hơn**: `--stt-model large-v3` (nhận dạng đúng → dịch đúng hơn)

### Video bị lỗi codec

**Triệu chứng**: Bước `compose` lỗi "Unknown encoder" hoặc video output bị hỏng.

**Cách xử lý:**

```bash
# Dùng codec an toàn nhất (luôn hoạt động)
python -m src.main run "https://..." --video-codec libx264 --hw-accel false
```

### Hết RAM khi chạy Whisper

**Triệu chứng**: Máy treo hoặc lỗi "out of memory" ở bước `stt`.

**Cách xử lý:**

```bash
# Chuyển sang model nhỏ hơn
python -m src.main run "https://..." --stt-model small

# Hoặc bắt buộc dùng CPU (ít RAM GPU hơn)
python -m src.main run "https://..." --device cpu
```

### API key hết hạn hoặc hết quota

**Triệu chứng**: Lỗi "authentication failed", "rate limit exceeded", hoặc "insufficient quota".

**Cách xử lý:**

1. Kiểm tra key: Mở file `.env` và đảm bảo key đúng
2. Kiểm tra quota: Đăng nhập website provider để xem số dư
3. Nạp thêm credit hoặc đổi provider

```bash
# Đổi sang provider khác tạm thời
python -m src.main run "https://..." --llm-model "groq/llama3-8b-8192"
```

### OCR không phát hiện được phụ đề

**Triệu chứng**: Dùng `--blur-regions auto` nhưng phụ đề Trung vẫn còn nguyên.

**Cách xử lý:**

1. **Tăng số frame sample**: `--ocr-samples 15` (mặc định 9)
2. **Giảm ngưỡng nhận dạng**: `--ocr-confidence 0.3` (mặc định 0.5)
3. **Dùng blur thủ công**: `--blur-regions default` (che vùng dưới video — phù hợp 90% video Trung Quốc)

```bash
# Thử điều chỉnh OCR
python -m src.main run "https://..." \
  --blur-regions auto \
  --ocr-samples 15 \
  --ocr-confidence 0.3
```

### Whisper nhận dạng sai (Apple Silicon)

**Triệu chứng**: Output toàn ký tự lạ, câu vô nghĩa.

**Cách xử lý**: Pipeline đã tự xử lý vấn đề này, nhưng nếu vẫn lỗi:

```bash
# Ép dùng CPU
python -m src.main run "https://..." --device cpu
```

---

## 💡 Mẹo và Best Practices

### Chọn cấu hình phù hợp phần cứng

| Máy | Whisper model | Ghi chú |
|-----|--------------|---------|
| MacBook Air M1 (8GB) | `small` | Tránh `medium`+, có thể hết RAM |
| MacBook Pro M1/M2 (16GB) | `medium` | Cấu hình tối ưu, GPU tăng tốc 5x |
| MacBook Pro M2/M3 (32GB+) | `large-v3` | Chất lượng cao nhất |
| Linux + NVIDIA GPU | `large-v3` | CUDA tăng tốc đáng kể |
| Linux không GPU | `small` hoặc `medium` | Chậm nhưng hoạt động |

### Tiết kiệm chi phí API

1. **Dùng MiniMax** thay OpenAI — rẻ hơn nhiều cho tiếng Trung→Việt
2. **Test trước với model nhỏ**: Chạy thử `--stt-model tiny` để kiểm tra pipeline trước khi dùng model lớn
3. **Dry run**: `--dry-run` để xem pipeline plan mà không tốn API
4. **Groq free tier**: Dùng `--llm-model "groq/llama3-8b-8192"` để test miễn phí (chất lượng dịch thấp hơn)
5. **Ollama local**: Chạy LLM trên máy, hoàn toàn miễn phí: `--llm-model "ollama/llama3"`

### Tối ưu chất lượng dịch

1. **Luôn bật topic detection** (mặc định đã bật) — pipeline tự phân tích nội dung để dịch chính xác hơn
2. **Thêm glossary** cho lĩnh vực cụ thể — giúp dịch thuật nhất quán
3. **Dùng human review** cho video quan trọng — `--human-review`
4. **Bước review tự động** (mặc định bật) — LLM tự kiểm tra và sửa văn phong

### Sử dụng transform (chống trùng lặp)

Nếu bạn upload video lên nhiều nền tảng (YouTube, TikTok, Facebook...), dùng transform để mỗi bản hơi khác nhau:

```bash
python -m src.main run "https://..." \
  --flip \
  --zoom 0.95 \
  --brightness 0.03 \
  --noise 3
```

Giải thích:
- `--flip` → Lật ngang video
- `--zoom 0.95` → Zoom out 5%
- `--brightness 0.03` → Thay đổi độ sáng nhẹ
- `--noise 3` → Thêm nhiễu không nhìn thấy

Các thay đổi này không ảnh hưởng chất lượng xem nhưng giúp video "khác biệt" trên mỗi nền tảng.

### Quản lý output

```bash
# Xem danh sách video đã dub
ls -la output/

# Xem thống kê pipeline (nếu đã chạy nhiều video)
python -m src.main stats

# Xem chi tiết 1 job cụ thể
python -m src.main stats --job abc12345

# Xuất thống kê ra file
python -m src.main stats --export csv
```

### Watermark tùy chỉnh

Mặc định pipeline thêm logo watermark lên video. Tùy chỉnh:

```bash
# Tắt watermark
python -m src.main run "https://..." --no-watermark

# Watermark ở góc trên trái, trong suốt hơn
python -m src.main run "https://..." \
  --watermark-position top_left \
  --watermark-opacity 0.15

# Watermark tĩnh (không di chuyển)
python -m src.main run "https://..." --watermark-mode static

# Đổi logo
python -m src.main run "https://..." --watermark-logo path/to/my-logo.png
```

---

## ❓ Câu hỏi thường gặp (FAQ)

### Tool có miễn phí không?

Tool pipeline hoàn toàn miễn phí và mã nguồn mở. Tuy nhiên, bạn cần trả phí cho:
- **API dịch thuật** (LLM): ~$0.01–$0.05/video (hoặc miễn phí nếu dùng Ollama local)
- **API nhận dạng giọng nói** (Whisper): Miễn phí — chạy trên máy bạn

### Mỗi video mất bao lâu?

Tùy thuộc vào độ dài video, model Whisper, và tốc độ mạng. Ước tính cho video 5 phút:

| Bước | Thời gian ước tính |
|------|-------------------|
| Tải video | 5–30 giây |
| Nhận dạng giọng nói | 30 giây – 3 phút (tùy model) |
| Dịch thuật | 5–15 giây |
| Tạo giọng đọc | 10–30 giây |
| Ghép video | 15–60 giây |
| **Tổng** | **~1–5 phút** |

### Tool hỗ trợ video từ nguồn nào?

- ✅ YouTube
- ✅ Douyin (抖音)
- ✅ Xiaohongshu (小红书)
- ✅ Bilibili
- ✅ Link trực tiếp đến file .mp4
- ✅ Bất kỳ nguồn nào yt-dlp hỗ trợ ([danh sách đầy đủ](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md))

### Có thể dub sang ngôn ngữ khác không?

Hiện tại tool được tối ưu cho **tiếng Trung → tiếng Việt**. Về lý thuyết có thể chỉnh để dub sang ngôn ngữ khác, nhưng cần sửa code (prompt dịch, giọng TTS, glossary).

### Video dài tối đa bao nhiêu?

Không giới hạn cứng, nhưng:
- Video **dưới 10 phút**: Chạy tốt trên hầu hết máy
- Video **10–30 phút**: Cần máy 16GB RAM+, kiên nhẫn chờ bước Whisper
- Video **trên 30 phút**: Khuyến nghị dùng `--stt-model small` để tránh hết RAM

### Tôi có thể chạy pipeline khi tắt internet không?

Một phần:
- ❌ **Cần internet**: Tải video, gọi API dịch thuật (LLM), tạo giọng đọc (Edge-TTS)
- ✅ **Không cần internet**: Nhận dạng giọng nói (Whisper chạy local)
- ✅ **Hoàn toàn offline** nếu dùng Ollama (LLM local) + video đã tải sẵn — nhưng sẽ mất tính năng TTS (Edge-TTS cần internet)

### Làm sao xem lại video đã dub trước đó?

Tất cả video output nằm trong thư mục `output/`. File trung gian nằm trong `temp/<job-id>/` (nếu bạn dùng `--keep-temp`).

```bash
# Xem danh sách video output
ls output/

# Xem thống kê các job đã chạy
python -m src.main stats
```

### Tôi muốn sửa bản dịch sau khi đã tạo video xong, có được không?

Có! Dùng lệnh `re-render` để tạo lại video với phụ đề đã sửa:

```bash
# Sửa file SRT trực tiếp
nano temp/<job-id>/transcript_vi.srt

# Re-render — chỉ chạy lại tts → compose → metadata → thumbnail
python -m src.main re-render --job <job-id> \
  --subtitle-file temp/<job-id>/transcript_vi.srt
```

Lệnh `re-render` tái sử dụng video đã blur, chỉ tạo lại giọng đọc + ghép video — nhanh hơn nhiều so với chạy lại toàn bộ pipeline.

### Pipeline có thay đổi video gốc không?

Không. Video gốc được giữ nguyên trong `temp/<job-id>/original.mp4`. Pipeline tạo bản copy mới, không bao giờ sửa file gốc.

### Thumbnail trông như thế nào?

Pipeline tự chọn frame đẹp nhất từ video, thêm:
- Gradient tối ở phía dưới (dễ đọc text)
- Tiêu đề tiếng Việt (tự dịch từ tiêu đề gốc)
- Logo ở góc trên phải

Tùy chỉnh text trên thumbnail:

```bash
python -m src.main run "https://..." --thumbnail-text "5 Bí Quyết Làm Đẹp"
```

Tắt thumbnail: `--no-thumbnail`

---

> 📖 Để tra cứu đầy đủ CLI flags, config options, và kiến trúc kỹ thuật, xem [README.md](README.md).

---
name: Video Watermark Integration
description: Tích hợp logo watermark (chìm/ẩn) vào video bằng FFmpeg và Python. Hỗ trợ visible watermark (overlay mờ, di chuyển, fade) và invisible watermark (steganography).
---

# Video Watermark Integration Skill

## Tổng Quan

Skill này hướng dẫn AI Agent tích hợp logo watermark vào video theo 2 hướng tiếp cận:

| Loại | Công cụ | Mục đích | Khi nào dùng |
|------|---------|----------|-------------|
| **Visible Watermark** | FFmpeg | Logo hiện mờ trên video | Branding, anti-piracy, demo/preview |
| **Invisible Watermark** | Python libs | Logo ẩn trong pixel | Bảo vệ bản quyền pháp lý, truy vết nguồn |

---

## Yêu Cầu Hệ Thống

### Bắt buộc
- **FFmpeg** ≥ 5.0 (kiểm tra: `ffmpeg -version`)
- Logo dạng **PNG với alpha channel** (RGBA) — kiểm tra: `file logo.png`

### Tuỳ chọn (cho invisible watermark)
- Python ≥ 3.10
- Thư viện: `video-invisible-watermark`, `opencv-python`, `scipy`

### Kiểm tra trước khi bắt đầu

```bash
# Kiểm tra FFmpeg
ffmpeg -version 2>&1 | head -1

# Kiểm tra thông tin logo
file logo.png
# Kỳ vọng: PNG image data, ... RGBA, non-interlaced

# Kiểm tra thông tin video
ffprobe -hide_banner input.mp4 2>&1 | grep -E "Duration|Stream.*Video"
```

> **QUAN TRỌNG**: Logo thường cần được scale nhỏ lại. Quy tắc: **chiều rộng logo = 5-15% chiều rộng video**. Ví dụ: video 720px → logo 60-110px.

---

## Phần 1: Visible Watermark (FFmpeg)

### 1.1 Cấu trúc lệnh chung

```bash
ffmpeg -i <video_input> -i <logo_png> \
  -filter_complex "\
    [1:v]scale=<WIDTH>:-1,format=rgba,colorchannelmixer=aa=<OPACITY>[wm];\
    [0:v][wm]overlay=<X>:<Y>\
  " \
  -c:v libx264 -crf 18 -c:a copy <output>
```

**Giải thích các tham số:**

| Tham số | Ý nghĩa | Giá trị ví dụ |
|---------|---------|---------------|
| `scale=<WIDTH>:-1` | Thu nhỏ logo, giữ tỷ lệ | `scale=100:-1` |
| `format=rgba` | Đảm bảo có kênh alpha | Luôn giữ nguyên |
| `colorchannelmixer=aa=<OPACITY>` | Độ trong suốt (0.0→1.0) | `aa=0.25` = 25% |
| `overlay=<X>:<Y>` | Vị trí đặt logo | Xem bảng vị trí bên dưới |
| `-c:v libx264 -crf 18` | Codec & chất lượng | CRF 15-23, thấp=đẹp hơn |
| `-c:a copy` | Giữ nguyên audio | Luôn giữ nguyên |

### 1.2 Bảng vị trí đặt logo

```
┌─────────────────────────────────────┐
│ overlay=20:20        overlay=W-w-20:20 │
│ (Trên-Trái)         (Trên-Phải)       │
│                                         │
│        overlay=(W-w)/2:(H-h)/2          │
│              (Chính giữa)               │
│                                         │
│ overlay=20:H-h-20   overlay=W-w-20:H-h-20│
│ (Dưới-Trái)         (Dưới-Phải) ✅      │
└─────────────────────────────────────┘
```

- `W`, `H` = chiều rộng, chiều cao **video**
- `w`, `h` = chiều rộng, chiều cao **logo**
- Số `20` = padding (pixel) từ viền, có thể thay đổi

### 1.3 Phương án A: Watermark cố định

Logo đặt cố định tại một vị trí suốt video.

```bash
ffmpeg -i input.mp4 -i logo.png \
  -filter_complex "\
    [1:v]scale=100:-1,format=rgba,colorchannelmixer=aa=0.25[wm];\
    [0:v][wm]overlay=W-w-15:H-h-15\
  " \
  -c:v libx264 -crf 18 -c:a copy output_static.mp4
```

**Khi nào dùng**: Branding đơn giản, video chính thức.

### 1.4 Phương án B: Watermark di chuyển (Moving)

Logo di chuyển liên tục trên video, tăng khó khăn cho việc cắt bỏ.

```bash
ffmpeg -i input.mp4 -i logo.png \
  -filter_complex "\
    [1:v]scale=80:-1,format=rgba,colorchannelmixer=aa=0.2[wm];\
    [0:v][wm]overlay='mod(t*50,W)':'mod(t*30,H)'\
  " \
  -c:v libx264 -crf 18 -c:a copy output_moving.mp4
```

**Tham số di chuyển:**
- `t*50` = tốc độ ngang 50px/giây (tăng số = nhanh hơn)
- `t*30` = tốc độ dọc 30px/giây
- `mod(...)` = lặp lại khi logo ra khỏi khung hình

**Khi nào dùng**: Anti-piracy, demo video có bản quyền, video preview.

### 1.5 Phương án C: Watermark Fade In/Out

Logo mờ dần xuất hiện và biến mất.

```bash
ffmpeg -i input.mp4 -loop 1 -i logo.png \
  -filter_complex "\
    [1:v]scale=100:-1,format=rgba,colorchannelmixer=aa=0.3,\
    fade=in:st=0:d=1:alpha=1,\
    fade=out:st=18:d=2:alpha=1[wm];\
    [0:v][wm]overlay=W-w-20:H-h-20:shortest=1\
  " \
  -c:a copy output_fade.mp4
```

**Tham số fade:**
- `-loop 1` — **bắt buộc** khi dùng fade (biến ảnh thành video stream)
- `fade=in:st=0:d=1:alpha=1` — Fade in từ giây 0, kéo dài 1 giây
- `fade=out:st=18:d=2:alpha=1` — Fade out từ giây 18, kéo dài 2 giây
- `shortest=1` — Dừng khi video ngắn nhất kết thúc
- Điều chỉnh `st` (start time) và `d` (duration) theo độ dài video

**Khi nào dùng**: Video chuyên nghiệp, intro/outro branding.

### 1.6 Phương án D: Watermark theo khoảng thời gian

Logo chỉ hiện trong 1 khoảng thời gian cụ thể.

```bash
ffmpeg -i input.mp4 -i logo.png \
  -filter_complex "\
    [1:v]scale=100:-1,format=rgba,colorchannelmixer=aa=0.3[wm];\
    [0:v][wm]overlay=W-w-20:H-h-20:enable='between(t,2,15)'\
  " \
  -c:v libx264 -crf 18 -c:a copy output_timed.mp4
```

- `between(t,2,15)` = chỉ hiện từ giây 2 đến giây 15

**Khi nào dùng**: Hiện logo đúng lúc cần thiết, tránh che nội dung quan trọng.

### 1.7 Phương án E: Watermark lặp pattern (tiled)

Phủ logo lặp lại trên toàn bộ video (giống watermark ảnh stock).

```bash
ffmpeg -i input.mp4 -i logo.png \
  -filter_complex "\
    [1:v]scale=60:-1,format=rgba,colorchannelmixer=aa=0.1[wm];\
    color=s=720x1280:c=black@0[base];\
    [base][wm]overlay='mod(X,150)':'mod(Y,150)':repeatlast=1[pattern];\
    [0:v][pattern]overlay=0:0\
  " \
  -c:v libx264 -crf 18 -c:a copy output_tiled.mp4
```

> Lưu ý: Cách này phức tạp hơn. Phương án đơn giản hơn là tạo 1 ảnh tiled pattern sẵn rồi overlay.

---

## Phần 2: Invisible Watermark (Python)

### 2.1 Khi nào cần invisible watermark

- Cần **chứng minh pháp lý** quyền sở hữu
- Cần **truy vết** ai rò rỉ video
- Không muốn ảnh hưởng trải nghiệm xem

### 2.2 Phương pháp sử dụng `video-invisible-watermark`

```bash
pip install video-invisible-watermark
```

```python
from video_invisible_watermark import embed_watermark_to_video, extract_watermark_from_video

# Nhúng watermark ẩn
embed_watermark_to_video(
    video_path="input.mp4",
    watermark_path="logo.png",
    output_path="output_invisible.mp4"
)

# Trích xuất watermark để xác minh
extract_watermark_from_video(
    video_path="output_invisible.mp4",
    output_path="extracted_logo.png"
)
```

- Sử dụng **DCT** trên kênh luminance (Y) của YUV
- Bền với nén nhẹ, nhưng có thể mất khi resize mạnh

### 2.3 Phương pháp nâng cao: `blind-video-watermark`

```bash
git clone https://github.com/eluv-io/blind-video-watermark.git
cd blind-video-watermark && pip install .
```

- **Blind watermark**: Không cần video gốc để trích xuất
- Bền với nén, resize, thay đổi frame rate

### 2.4 So sánh kỹ thuật invisible watermark

| Kỹ thuật | Độ bền | Tốn tài nguyên | Độ phức tạp |
|----------|--------|----------------|-------------|
| LSB | ⭐ Thấp | ⭐ Ít | ⭐ Dễ |
| DCT | ⭐⭐ Trung bình | ⭐⭐ Vừa | ⭐⭐ Vừa |
| DWT | ⭐⭐⭐ Cao | ⭐⭐⭐ Nhiều | ⭐⭐⭐ Khó |
| DWT+DCT+SVD | ⭐⭐⭐ Rất cao | ⭐⭐⭐ Rất nhiều | ⭐⭐⭐ Rất khó |

---

## Phần 3: Hướng Dẫn Ra Quyết Định

### Flowchart chọn phương án

```
Mục đích watermark là gì?
│
├─ Branding / nhận diện thương hiệu
│  └─ Dùng: Phương án A (cố định) hoặc C (fade)
│
├─ Anti-piracy / chống sao chép
│  └─ Dùng: Phương án B (di chuyển)
│
├─ Video preview / demo
│  └─ Dùng: Phương án B (di chuyển) hoặc D (theo thời gian)
│
├─ Bảo vệ bản quyền pháp lý
│  └─ Dùng: Invisible watermark (Phần 2)
│
└─ Truy vết nguồn rò rỉ
   └─ Dùng: Invisible watermark với ID riêng mỗi bản
```

### Bảng tham số khuyến nghị

| Mục đích | Opacity | Logo size | Vị trí |
|----------|---------|-----------|--------|
| Branding nhẹ | 15-25% | 5-8% W | Góc dưới phải |
| Branding rõ | 40-60% | 10-15% W | Góc dưới phải |
| Anti-piracy | 15-20% | 5-10% W | Di chuyển |
| Demo/Preview | 30-50% | 15-20% W | Chính giữa |

> `W` = chiều rộng video

---

## Phần 4: Batch Processing

### Xử lý nhiều video cùng lúc

```bash
#!/bin/bash
# batch_watermark.sh
# Thêm moving watermark cho tất cả video trong thư mục

LOGO="logo.png"
LOGO_SIZE=80
OPACITY=0.2
SPEED_X=50
SPEED_Y=30
OUTPUT_DIR="watermarked"

mkdir -p "$OUTPUT_DIR"

for video in *.mp4; do
  [ "$video" = "*.mp4" ] && continue
  echo "Processing: $video"
  ffmpeg -y -i "$video" -i "$LOGO" \
    -filter_complex "\
      [1:v]scale=${LOGO_SIZE}:-1,format=rgba,colorchannelmixer=aa=${OPACITY}[wm];\
      [0:v][wm]overlay='mod(t*${SPEED_X},W)':'mod(t*${SPEED_Y},H)'\
    " \
    -c:v libx264 -crf 18 -c:a copy \
    "$OUTPUT_DIR/${video%.mp4}_wm.mp4"
done

echo "Done! Output in: $OUTPUT_DIR/"
```

**Cách dùng:**
```bash
chmod +x batch_watermark.sh
./batch_watermark.sh
```

---

## Phần 5: Troubleshooting

| Lỗi | Nguyên nhân | Giải pháp |
|-----|------------|-----------|
| Logo không hiện | Opacity quá thấp hoặc logo quá nhỏ | Tăng `aa=` hoặc `scale=` |
| Logo bị méo | Thiếu `-1` trong scale | Dùng `scale=100:-1` |
| Video bị đen | Filter sai cú pháp | Kiểm tra dấu ngoặc, dấu `,` và `;` |
| Mất audio | Thiếu `-c:a copy` | Thêm `-c:a copy` |
| File quá lớn | CRF quá thấp | Tăng CRF (18→23) |
| Logo không trong suốt | Logo không có alpha | Dùng PNG RGBA, kiểm tra bằng `file logo.png` |
| Lỗi "No such filter" | FFmpeg cũ | Cập nhật FFmpeg ≥ 5.0 |

# Background Music Library

Thư mục chứa file nhạc nền cho video pipeline.

## Cách sử dụng

1. Đặt file nhạc (`.mp3`, `.wav`, `.m4a`, `.ogg`) vào thư mục này
2. Khi chạy pipeline, dùng flag `--bgm <tên-file>`:

```bash
python -m src.main run "<url>" --bgm chill.mp3
```

## Cấu hình

Điều chỉnh volume, fade in/out trong `config.yaml` → section `bgm:`.

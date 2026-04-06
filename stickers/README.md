# Sticker Library

Thư mục chứa sticker (hình ảnh) để overlay lên video.

## Cách tổ chức

Tạo subfolder theo chủ đề, đặt file ảnh (PNG, JPG, WebP, GIF) vào:

```
stickers/
├── cute/
│   ├── star.png
│   ├── heart.png
│   └── ...
├── emoji/
│   ├── laugh.png
│   └── ...
└── holiday/
    └── ...
```

## Cách sử dụng

```bash
python -m src.main run "<url>" --sticker cute
```

Pipeline sẽ chọn **random** sticker từ subfolder `cute/`, hiển thị lần lượt trên video.

## Cấu hình

Điều chỉnh vị trí, kích thước, opacity, thời gian hiển thị trong `config.yaml` → section `sticker:`.

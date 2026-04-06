---
name: edge-tts-vietnamese
description: Tạo giọng đọc tiếng Việt cho YouTube Shorts với edge-tts. Hỗ trợ 3 phong cách thuyết minh (năng động, từ tốn, kịch tính).
---

# Edge-TTS Vietnamese — YouTube Shorts Narration

Skill này hướng dẫn cách sử dụng thư viện `edge-tts` để tạo giọng đọc tiếng Việt tối ưu cho YouTube Shorts.

## Yêu Cầu

```bash
pip install edge-tts
```

## Giọng Đọc Tiếng Việt

| Voice ID | Giới tính | Giọng vùng | Ký hiệu |
|---|---|---|---|
| `vi-VN-HoaiMyNeural` | Nữ | Miền Nam | `hoaimy` |
| `vi-VN-NamMinhNeural` | Nam | Miền Bắc | `namminh` |

## 3 Phong Cách Thuyết Minh

### 🎯 Style 1: Nhanh, Năng Động (`energetic`)

**Dùng cho**: Trending, giải trí, top list, fact thú vị, reaction

| Param | Value | Mục đích |
|---|---|---|
| `voice` | `vi-VN-HoaiMyNeural` | Giọng nữ — sôi nổi, trẻ trung |
| `rate` | `+20%` | Nhanh hơn → tạo cảm giác hấp dẫn, khẩn cấp |
| `pitch` | `+3Hz` | Cao hơn nhẹ → nghe năng động |
| `volume` | `+10%` | To hơn nhẹ → nổi bật trên nền nhạc |

**CLI:**
```bash
edge-tts --voice vi-VN-HoaiMyNeural --rate=+20% --pitch=+3Hz --volume=+10% \
  --text "Nội dung..." --write-media output.mp3 --write-subtitles output.srt
```

**Python:**
```python
communicate = edge_tts.Communicate(
    text="Nội dung...",
    voice="vi-VN-HoaiMyNeural",
    rate="+20%",
    pitch="+3Hz",
    volume="+10%",
)
```

---

### 📖 Style 2: Rõ Ràng, Từ Tốn (`clear`)

**Dùng cho**: Kiến thức, tin tức, khoa học, giáo dục, review

| Param | Value | Mục đích |
|---|---|---|
| `voice` | `vi-VN-NamMinhNeural` | Giọng nam — uy tín, chuyên nghiệp |
| `rate` | `-5%` | Chậm nhẹ → người nghe kịp hiểu |
| `pitch` | `+0Hz` | Tự nhiên, không thay đổi |
| `volume` | `+5%` | Đủ rõ, không quá to |

**CLI:**
```bash
edge-tts --voice vi-VN-NamMinhNeural --rate=-5% --pitch=+0Hz --volume=+5% \
  --text "Nội dung..." --write-media output.mp3 --write-subtitles output.srt
```

**Python:**
```python
communicate = edge_tts.Communicate(
    text="Nội dung...",
    voice="vi-VN-NamMinhNeural",
    rate="-5%",
    pitch="+0Hz",
    volume="+5%",
)
```

---

### 🎭 Style 3: Kịch Tính, Trầm Ấm (`dramatic`)

**Dùng cho**: Truyện kể, motivational, bí ẩn, kinh dị, lịch sử

| Param | Value | Mục đích |
|---|---|---|
| `voice` | `vi-VN-NamMinhNeural` | Giọng nam — trầm, sâu lắng |
| `rate` | `-20%` | Chậm rõ rệt → kịch tính, nhấn mạnh |
| `pitch` | `-4Hz` | Trầm hơn → tạo cảm giác uy lực, bí ẩn |
| `volume` | `+15%` | To hơn → tạo sức nặng cho giọng đọc |

**CLI:**
```bash
edge-tts --voice vi-VN-NamMinhNeural --rate=-20% --pitch=-4Hz --volume=+15% \
  --text "Nội dung..." --write-media output.mp3 --write-subtitles output.srt
```

**Python:**
```python
communicate = edge_tts.Communicate(
    text="Nội dung...",
    voice="vi-VN-NamMinhNeural",
    rate="-20%",
    pitch="-4Hz",
    volume="+15%",
)
```

---

## Tạo Audio + Subtitle (Python Template)

Dùng đoạn code sau để tạo cả file MP3 và SRT subtitle cùng lúc:

```python
import asyncio
import edge_tts

async def generate_tts(text: str, output_mp3: str, output_srt: str,
                       voice: str = "vi-VN-HoaiMyNeural",
                       rate: str = "+0%", pitch: str = "+0Hz", volume: str = "+0%"):
    """Tạo audio MP3 + subtitle SRT từ văn bản tiếng Việt."""
    communicate = edge_tts.Communicate(
        text=text, voice=voice,
        rate=rate, pitch=pitch, volume=volume,
    )
    submaker = edge_tts.SubMaker()

    with open(output_mp3, "wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                submaker.feed(chunk)

    with open(output_srt, "w", encoding="utf-8") as sub_file:
        sub_file.write(submaker.get_srt())

# Sử dụng:
asyncio.run(generate_tts(
    text="Xin chào các bạn!",
    output_mp3="output.mp3",
    output_srt="output.srt",
    voice="vi-VN-HoaiMyNeural",
    rate="+20%", pitch="+3Hz", volume="+10%",  # Style: energetic
))
```

## Bảng Tra Cứu Nhanh

```
STYLE        VOICE                  RATE    PITCH   VOLUME
─────────────────────────────────────────────────────────────
energetic    vi-VN-HoaiMyNeural     +20%    +3Hz    +10%
clear        vi-VN-NamMinhNeural     -5%    +0Hz     +5%
dramatic     vi-VN-NamMinhNeural    -20%    -4Hz    +15%
```

## Lưu Ý Quan Trọng

1. **Giá trị âm trên CLI**: Phải dùng `--rate=-20%` (có dấu `=`), KHÔNG dùng `--rate -20%`
2. **Rate range**: `-50%` đến `+100%`
3. **Pitch range**: `-50Hz` đến `+50Hz`
4. **Volume range**: `-50%` đến `+100%`
5. **Yêu cầu mạng**: edge-tts cần kết nối internet (dùng dịch vụ online của Microsoft Edge)
6. **Subtitle**: Luôn tạo SRT kèm audio — rất quan trọng cho YouTube Shorts vì nhiều người xem tắt tiếng

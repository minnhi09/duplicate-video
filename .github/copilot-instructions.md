# Copilot Instructions

- Không tự động commit code
- Sử dụng skill tại @.github/card-subtitle.md khi cần thực hiện render subtitle tiếng Việt trên video
- Sử dụng skill tại @.github/edge-tts khi cần thực hiện text to speech tiếng Việt
- Sử dụng skill tại @.github/watermark.md khi cần thực hiện chức năng watermark trong video

## Project Overview

CLI pipeline that dubs Chinese (小红书/Douyin) videos into Vietnamese: downloads video, transcribes Chinese audio (Whisper), translates to Vietnamese (LLM), generates Vietnamese voiceover (Edge-TTS), blurs hardcoded Chinese subtitles (PaddleOCR), and composes the final video with burned-in Vietnamese subtitles.

## Setup & Commands

```bash
# Activate venv (required before all commands)
source .venv/bin/activate

# Install dependencies
uv pip install -e .

# Run full pipeline
python -m src.main run "<video-url>" --verbose

# Run single step (for debugging)
python -m src.main run "<video-url>" --step stt

# Resume failed job from checkpoint
python -m src.main resume --job <job-id> --verbose

# Show current config
python -m src.main config --show
```

No test suite or linter is configured.

## Architecture

### Pipeline Flow

The pipeline runs 8 sequential steps orchestrated by `Pipeline` in `src/pipeline.py`. Each step reads from and writes to a job directory under `temp/<job-id>/`:

```
download → extract → stt → translate → tts → blur → compose → metadata
                                                          ↓
                                                    output/<title>.mp4
```

Steps `stt→translate→tts` (audio branch) and `blur` (video branch) are logically independent after `extract` and can run in parallel via `_run_parallel_steps()`, though the default sequential path runs all 8 in order.

### Step Contract

Every step function lives in `src/steps/step<N>_<name>.py` and follows this signature:

```python
def step_function(input_path: Path, output_dir: Path, config: AppConfig, ...) -> StepResult
```

- Always returns `StepResult` (never raises) — wraps all logic in try/except
- Tracks execution time with `time.time()` start/end
- Logs progress with `logger.info()` (indented with 2 spaces for step-level output)
- Uses private `_helper()` functions for internal logic

### Key Files Between Steps

| File in `temp/<job-id>/` | Produced by | Consumed by |
|---|---|---|
| `original.mp4` | download | extract |
| `video_only.mp4`, `audio.wav` | extract | blur, stt |
| `transcript_zh.srt` | stt | translate |
| `transcript_vi.srt` | translate | tts, compose |
| `voiceover_vi.wav` | tts | compose |
| `video_blurred.mp4` | blur | compose |
| `final.mp4` | compose | metadata |
| `video_meta.json` | download | metadata |
| `state.json` | pipeline | pipeline (checkpoint/resume) |

### Config System

`config.yaml` → loaded into `AppConfig` dataclass (nested: `config.llm`, `config.stt`, `config.translation`, `config.tts`, `config.blur`, `config.output`, `config.download`). API keys are in `.env` and loaded via `python-dotenv`. Config is always injected as a parameter, never accessed globally.

### LLM Integration

All LLM calls go through `src/utils/llm_client.py` → `llm_completion()` which wraps LiteLLM. Model format is `provider/model` (e.g., `anthropic/claude-3-haiku-20240307`). Translation and metadata steps can override the default LLM model via `config.translation.model`. Failed LLM calls degrade gracefully — translation falls back to original Chinese text.

### Device/Hardware Detection

`src/utils/device.py` handles GPU detection: Whisper uses MPS on Apple Silicon (with CPU fallback), PaddleOCR runs CPU-only on macOS, and ffmpeg uses VideoToolbox hardware encoding on macOS. Always test MPS code paths with CPU fallback since MPS can produce NaN values.

### MPS (Apple Silicon) Limitations for Whisper

Tested on MacBook Pro M1, PyTorch 2.10.0, Whisper 20250625:

- **fp16 is broken on MPS**: NaN logits in sampling (temp>0), garbage output in argmax (temp=0)
- **word_timestamps is broken on MPS**: DTW alignment uses float64 internally, which MPS doesn't support
- **Working config**: `device="mps", fp16=False, word_timestamps=False` — identical output to CPU, **5.7x faster** with medium model
- Only `medium` and larger models benefit from MPS acceleration (`small` shows no speedup)
- `get_whisper_transcribe_params(device)` in `device.py` returns the correct params per device
- PaddleOCR does **not** support MPS — always runs on CPU

## Conventions

- **Language**: Code and comments in English; user-facing content and README in Vietnamese
- **Imports**: Use `src.` prefix for all internal imports (package runs as `python -m src.main`)
- **Error handling**: Steps return `StepResult(success=False, error=...)` instead of raising exceptions
- **FFmpeg**: All ffmpeg calls go through `src/utils/ffmpeg_utils.run_ffmpeg()` which adds `-y -hide_banner -loglevel warning`
- **SRT files**: Parsed/written via `src/utils/srt_utils.py` using `pysrt` library, converted to/from `Segment` dataclass
- **PaddleOCR API**: Uses the new `predict()` method (not the deprecated `ocr()`) — returns `rec_texts`, `rec_scores`, `dt_polys`
- **Direct URL downloads**: yt-dlp may return empty metadata for direct video URLs; `step1_download` has an ffprobe fallback for this

## Sample URL

- Use this URL for flow testing: http://103.126.161.214:8001/videos/9a1c78bd-a777-4cd0-a468-79c968894a99, this URL is a direct link to an .mp4 video.


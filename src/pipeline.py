"""Pipeline orchestrator: coordinates all 8 steps with checkpoint/resume."""

import json
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

from src.config import AppConfig, load_config_from_snapshot, save_config
from src.models import PipelineState, StepResult, VideoMeta
from src.steps.step1_download import download_video
from src.steps.step2_extract import extract_audio_and_video
from src.steps.step3_stt import transcribe_audio
from src.steps.step4_translate import translate_transcript
from src.steps.step4b_review import review_script
from src.steps.step5_tts import generate_voiceover
from src.steps.step6_blur import blur_subtitles
from src.steps.step7_compose import compose_video
from src.steps.step8_metadata import generate_metadata
from src.steps.step_human_review import human_review_translation
from src.steps.step_blur_preview import preview_blur_regions
from src.steps.step_thumbnail import generate_thumbnail
from src.utils.file_utils import cleanup_job_dir, create_job_dir, ensure_dir
from src.utils.logger import console, logger
from src.utils.metrics import JobMetrics
from src.utils.analytics_db import save_job as save_job_analytics
from src.utils.llm_client import set_metrics_collector, set_current_step

ALL_STEPS = [
    "download", "extract", "stt", "translate", "review",
    "human_review",    # human-in-the-loop: translation review (interactive)
    "tts",
    "blur_preview",    # human-in-the-loop: blur region preview (interactive)
    "blur",
    "compose", "metadata", "thumbnail"
]


class Pipeline:
    """Orchestrates the video dubbing pipeline."""

    def __init__(self, config: AppConfig, base_dir: Path = Path(".")):
        self.config = config
        self.temp_dir = ensure_dir(base_dir / "temp")
        self.output_dir = ensure_dir(base_dir / "output")
        self.state: PipelineState | None = None
        self.job_dir: Path | None = None
        self._skip_steps: set[str] = set()  # Steps to exclude (used by re_render)

    def run(
        self,
        url: str,
        from_step: str | None = None,
        single_step: str | None = None,
    ) -> bool:
        """Run the full pipeline or from a specific step.

        All runtime params (blur_regions, bgm, sticker, parallel, keep_temp,
        skip_metadata) are read from self.config.pipeline.

        Args:
            url: Video URL to process.
            from_step: Resume from this step (skip completed steps).
            single_step: Run only this step (for debugging).

        Returns:
            True if pipeline completed successfully.
        """
        # Read runtime params from config
        pcfg = self.config.pipeline

        # Create or resume job
        if from_step and self.state:
            logger.info(f"Resuming from step: {from_step}")
        else:
            job_id, self.job_dir = create_job_dir(self.temp_dir)
            self.state = PipelineState(
                job_id=job_id,
                source_url=url,
                created_at=datetime.now(timezone.utc).isoformat(),
                updated_at=datetime.now(timezone.utc).isoformat(),
            )
            logger.info(f"Starting new job: {job_id}")

        # Copy custom subtitle file to job dir if specified
        if self.config.pipeline.subtitle_file:
            self._copy_custom_subtitle()

        # Initialize metrics collector
        metrics = JobMetrics(
            job_id=self.state.job_id,
            source_url=self.state.source_url,
        )
        if self.config.analytics.enabled:
            set_metrics_collector(metrics)

        # Save config snapshot for resume (preserves all CLI overrides)
        snapshot_path = self.job_dir / "config_snapshot.yaml"
        if not snapshot_path.exists():
            save_config(self.config, snapshot_path)
            logger.debug(f"  Config snapshot saved: {snapshot_path.name}")

        # Determine which steps to run
        steps_to_run = self._get_steps_to_run(from_step, single_step)

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            for step_name in steps_to_run:
                task = progress.add_task(f"Step: {step_name}", total=None)
                self._update_state(current_step=step_name)
                set_current_step(step_name)

                result = self._run_step(step_name)
                metrics.record_step(result)

                # Capture video info from download step
                if step_name == "download" and result.success and self.state.video_meta:
                    meta = self.state.video_meta
                    metrics.set_video_info(meta.duration, meta.width, meta.height)

                if not result.success:
                    progress.update(task, description=f"Step: {step_name} ❌")
                    logger.error(
                        f"Step '{step_name}' failed: {result.error}\n"
                        f"Resume with: python -m src.main resume --job {self.state.job_id}"
                    )
                    metrics.finalize(success=False)
                    self._save_metrics(metrics)
                    self._print_summary(metrics)
                    return False

                progress.update(task, description=f"Step: {step_name} ✅ ({result.duration_seconds:.1f}s)", visible=False)
                logger.info(f"Step: {step_name} ✅ ({result.duration_seconds:.1f}s)")
                self.state.completed_steps.append(step_name)
                self._save_state()

        metrics.finalize(success=True)
        self._save_metrics(metrics)
        self._print_summary(metrics)
        logger.info("Pipeline completed successfully! 🎉")
        return True

    def resume(self, job_id: str) -> bool:
        """Resume a pipeline from its last checkpoint.

        Loads config from the job's config_snapshot.yaml if available,
        then applies any current CLI overrides on top.
        """
        self.job_dir = self.temp_dir / job_id
        state_path = self.job_dir / "state.json"

        if not state_path.exists():
            logger.error(f"No checkpoint found for job: {job_id}")
            return False

        # Load config snapshot from job dir (preserves original CLI overrides)
        snapshot_path = self.job_dir / "config_snapshot.yaml"
        if snapshot_path.exists():
            snapshot_config = load_config_from_snapshot(snapshot_path)
            # Merge snapshot values into current config (CLI overrides take priority
            # because they were already applied to self.config before resume() is called)
            self._merge_snapshot_config(snapshot_config)
            logger.debug("  Loaded config from snapshot")

        with open(state_path) as f:
            data = json.load(f)

        self.state = PipelineState(
            job_id=data["job_id"],
            source_url=data["source_url"],
            completed_steps=data.get("completed_steps", []),
            files=data.get("files", {}),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
        )

        # Find first incomplete step
        from_step = None
        for step in ALL_STEPS:
            if step not in self.state.completed_steps:
                from_step = step
                break

        if from_step is None:
            logger.info("All steps already completed.")
            return True

        return self.run(self.state.source_url, from_step=from_step)

    def re_render(self, job_id: str) -> bool:
        """Re-render video with a custom subtitle file.

        Reuses existing job artifacts (video_blurred.mp4, etc.) and re-runs
        tts → compose → metadata → thumbnail with the new subtitle.

        Requires config.pipeline.subtitle_file to be set before calling.
        """
        self.job_dir = self.temp_dir / job_id
        state_path = self.job_dir / "state.json"

        if not state_path.exists():
            logger.error(f"No checkpoint found for job: {job_id}")
            return False

        # Validate required artifacts exist
        required_files = ["video_blurred.mp4"]
        for fname in required_files:
            if not (self.job_dir / fname).exists():
                # Fall back to video_only.mp4 if blur was skipped
                if fname == "video_blurred.mp4" and (self.job_dir / "video_only.mp4").exists():
                    continue
                logger.error(f"Required file missing in job dir: {fname}")
                return False

        # Load config snapshot
        snapshot_path = self.job_dir / "config_snapshot.yaml"
        if snapshot_path.exists():
            snapshot_config = load_config_from_snapshot(snapshot_path)
            self._merge_snapshot_config(snapshot_config)
            logger.debug("  Loaded config from snapshot")

        with open(state_path) as f:
            data = json.load(f)

        # Reset steps that depend on subtitle
        rerender_steps = {"tts", "compose", "metadata", "thumbnail"}
        completed = [s for s in data.get("completed_steps", []) if s not in rerender_steps]

        self.state = PipelineState(
            job_id=data["job_id"],
            source_url=data["source_url"],
            completed_steps=completed,
            files=data.get("files", {}),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
        )

        # Clean stale TTS artifacts so clips are regenerated from new subtitle
        tts_clips_dir = self.job_dir / "tts_clips"
        if tts_clips_dir.exists():
            shutil.rmtree(tts_clips_dir)
        for f in self.job_dir.glob("voiceover_vi.*"):
            f.unlink()

        logger.info(f"Re-rendering job: {job_id} with custom subtitle")
        self._skip_steps = {"download", "extract", "blur_preview", "blur"}
        return self.run(self.state.source_url, from_step="tts")

    def _run_step(self, step_name: str) -> StepResult:
        """Execute a single pipeline step."""
        logger.debug(f"Running step: {step_name}")

        job = self.job_dir

        if step_name == "download":
            return download_video(self.state.source_url, job, self.config)

        elif step_name == "extract":
            return extract_audio_and_video(job / "original.mp4", job, self.config)

        elif step_name == "stt":
            return transcribe_audio(job / "audio.wav", job, self.config)

        elif step_name == "translate":
            return translate_transcript(
                job / "transcript_zh.srt", job, self.config
            )

        elif step_name == "review":
            return review_script(
                job / "transcript_vi.srt", job, self.config
            )

        elif step_name == "human_review":
            # Human review: use best available Vietnamese SRT
            srt_path = self._best_vi_srt(job)
            return human_review_translation(srt_path, job, self.config)

        elif step_name == "tts":
            # Prefer custom subtitle > human-reviewed > LLM-reviewed > original
            srt_path = self._resolve_subtitle_for_tts(job)
            return generate_voiceover(srt_path, job, self.config)

        elif step_name == "blur_preview":
            return preview_blur_regions(
                job / "video_only.mp4", job, self.config
            )

        elif step_name == "blur":
            return blur_subtitles(job / "video_only.mp4", job, self.config, self.config.pipeline.blur_regions)

        elif step_name == "compose":
            srt_path = self._resolve_subtitle_for_compose(job)
            audio_path = None if self.config.pipeline.skip_tts else job / "voiceover_vi.wav"
            return compose_video(
                job / "video_blurred.mp4",
                audio_path,
                srt_path,
                job,
                self.config,
                bgm=self.config.pipeline.bgm,
                sticker=self.config.pipeline.sticker,
            )

        elif step_name == "metadata":
            return generate_metadata(
                job / "final.mp4",
                job / "video_meta.json",
                job,
                self.output_dir,
                self.config,
            )

        elif step_name == "thumbnail":
            return generate_thumbnail(
                job / "final.mp4",
                job / "video_meta.json",
                job,
                self.output_dir,
                self.config,
                custom_title=getattr(self.config.pipeline, "thumbnail_text", None),
            )

        else:
            return StepResult(
                step_name=step_name,
                success=False,
                error=f"Unknown step: {step_name}",
            )

    def _run_parallel_steps(self) -> tuple[StepResult, StepResult]:
        """Run STT→Translate→TTS branch and Blur branch in parallel.

        Note: This is called when both branches are ready (after extract step).
        """
        def branch_a() -> StepResult:
            """STT → Translate → Review → Human Review → TTS"""
            steps = ["stt", "translate", "review", "human_review", "tts"]
            if self.config.pipeline.skip_tts:
                steps = ["stt", "translate"]
            for step in steps:
                result = self._run_step(step)
                if not result.success:
                    return result
                self.state.completed_steps.append(step)
                self._save_state()
            return result

        def branch_b() -> StepResult:
            """Blur subtitles"""
            result = self._run_step("blur")
            if result.success:
                self.state.completed_steps.append("blur")
                self._save_state()
            return result

        with ThreadPoolExecutor(max_workers=2) as executor:
            future_a = executor.submit(branch_a)
            future_b = executor.submit(branch_b)
            return future_a.result(), future_b.result()

    @staticmethod
    def _best_vi_srt(job: Path) -> Path:
        """Return the best available Vietnamese SRT file.

        Priority: human-reviewed > LLM-reviewed > original translation.
        """
        candidates = [
            job / "transcript_vi_human.srt",
            job / "transcript_vi_reviewed.srt",
            job / "transcript_vi.srt",
        ]
        for p in candidates:
            if p.exists():
                return p
        return candidates[-1]  # fallback to original even if missing

    def _resolve_subtitle_for_tts(self, job: Path) -> Path:
        """Resolve subtitle file for TTS step.

        Priority: custom subtitle file > best Vietnamese SRT.
        """
        custom = self._get_custom_subtitle_in_job(job)
        if custom:
            return custom
        return self._best_vi_srt(job)

    def _resolve_subtitle_for_compose(self, job: Path) -> Path:
        """Resolve subtitle file for compose step.

        Priority: custom subtitle file > best Vietnamese SRT.
        """
        custom = self._get_custom_subtitle_in_job(job)
        if custom:
            return custom
        return self._best_vi_srt(job)

    def _get_custom_subtitle_in_job(self, job: Path) -> Path | None:
        """Return path to custom subtitle file in job dir, if it exists."""
        if not self.config.pipeline.subtitle_file:
            return None
        src = Path(self.config.pipeline.subtitle_file)
        dest = job / f"custom_subtitle{src.suffix}"
        if dest.exists():
            return dest
        return None

    def _copy_custom_subtitle(self) -> None:
        """Copy the custom subtitle file into the job directory."""
        src = Path(self.config.pipeline.subtitle_file)
        if not src.exists():
            logger.error(f"Custom subtitle file not found: {src}")
            return
        dest = self.job_dir / f"custom_subtitle{src.suffix}"
        shutil.copy2(src, dest)
        logger.info(f"  Custom subtitle: {src} → {dest.name}")

    def _get_steps_to_run(
        self, from_step: str | None, single_step: str | None
    ) -> list[str]:
        """Determine which steps to run."""
        if single_step:
            return [single_step]

        if from_step:
            idx = ALL_STEPS.index(from_step)
            steps = ALL_STEPS[idx:]
        else:
            steps = list(ALL_STEPS)

        if self.config.pipeline.skip_metadata and "metadata" in steps:
            steps.remove("metadata")

        if not self.config.thumbnail.enabled and "thumbnail" in steps:
            steps.remove("thumbnail")

        if self.config.pipeline.skip_tts:
            for skip_step in ("review", "human_review", "tts"):
                if skip_step in steps:
                    steps.remove(skip_step)

        # Custom subtitle file: skip stt/translate/review/human_review
        if self.config.pipeline.subtitle_file:
            for skip_step in ("stt", "translate", "review", "human_review"):
                if skip_step in steps:
                    steps.remove(skip_step)

        # Explicit step exclusions (e.g. re-render skips blur)
        if self._skip_steps:
            steps = [s for s in steps if s not in self._skip_steps]

        return steps

    def _update_state(self, **kwargs) -> None:
        """Update pipeline state."""
        if self.state:
            for key, value in kwargs.items():
                setattr(self.state, key, value)
            self.state.updated_at = datetime.now(timezone.utc).isoformat()
            self._save_state()

    def _save_state(self) -> None:
        """Save pipeline state to checkpoint file."""
        if not self.state or not self.job_dir:
            return

        state_path = self.job_dir / "state.json"
        data = {
            "job_id": self.state.job_id,
            "source_url": self.state.source_url,
            "completed_steps": self.state.completed_steps,
            "current_step": self.state.current_step,
            "files": self.state.files,
            "created_at": self.state.created_at,
            "updated_at": self.state.updated_at,
        }
        with open(state_path, "w") as f:
            json.dump(data, f, indent=2)

    def _save_metrics(self, metrics: JobMetrics) -> None:
        """Save metrics to JSON file and analytics database."""
        try:
            if not self.job_dir:
                return
            metrics.save_json(self.job_dir / "metrics.json")

            if self.config.analytics.enabled:
                db_path = Path(self.config.analytics.db_path)
                save_job_analytics(db_path, metrics)
        except Exception as e:
            logger.debug(f"  Failed to save analytics: {e}")
        finally:
            # Clean up metrics collector
            set_metrics_collector(None)

    def _print_summary(self, metrics: JobMetrics) -> None:
        """Print a rich summary table after pipeline completion."""
        from rich.table import Table
        from rich.panel import Panel

        try:
            table = Table(show_header=False, box=None, padding=(0, 2))
            table.add_column("Step", style="cyan", min_width=14)
            table.add_column("Status", min_width=4)
            table.add_column("Time", style="dim", min_width=8)

            for step in metrics.steps:
                status = "✅" if step.success else "❌"
                duration = f"{step.duration_seconds:.1f}s"
                table.add_row(step.name, status, duration)

            total_dur = metrics.total_duration_seconds
            mins, secs = divmod(int(total_dur), 60)
            time_str = f"{mins}m {secs:02d}s" if mins > 0 else f"{secs}s"

            lines = [f"Job: {metrics.job_id}"]
            if metrics.video_resolution:
                lines.append(f"Video: {metrics.video_duration_seconds:.1f}s ({metrics.video_resolution})")
            lines.append(f"Total: {time_str}")
            if metrics.llm_calls:
                lines.append(
                    f"LLM: {metrics.total_tokens:,} tokens • ${metrics.total_cost_usd:.4f}"
                )

            header = "\n".join(lines)
            panel = Panel.fit(
                f"{header}\n\n{table}",
                title="📊 Pipeline Summary",
                border_style="green" if metrics.success else "red",
            )
            console.print()
            console.print(panel)
        except Exception:
            pass  # Never break pipeline for summary display

    def _merge_snapshot_config(self, snapshot: AppConfig) -> None:
        """Merge snapshot config into current config.

        Snapshot values are used as base, but current config values that were
        explicitly set via CLI flags take priority. Since CLI overrides are
        already applied to self.config before resume(), we use snapshot as
        the base and only fill in fields that are still at their defaults.
        """
        import dataclasses
        from src.config import AppConfig as _AC

        current = self.config
        default = _AC()

        for f in dataclasses.fields(current):
            current_val = getattr(current, f.name)
            default_val = getattr(default, f.name)
            snapshot_val = getattr(snapshot, f.name)

            if dataclasses.is_dataclass(current_val):
                # For nested dataclasses, merge field-by-field
                for sf in dataclasses.fields(current_val):
                    cv = getattr(current_val, sf.name)
                    dv = getattr(default_val, sf.name)
                    sv = getattr(snapshot_val, sf.name)
                    # If current value is still at default, use snapshot value
                    if cv == dv and sv != dv:
                        setattr(current_val, sf.name, sv)

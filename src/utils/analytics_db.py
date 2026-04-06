"""SQLite analytics database for cross-job metrics."""

import csv
import json
import sqlite3
from pathlib import Path

from src.utils.logger import logger
from src.utils.metrics import JobMetrics


def init_db(db_path: Path) -> None:
    """Create analytics tables if they don't exist."""
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY,
                source_url TEXT,
                video_duration REAL DEFAULT 0,
                video_resolution TEXT DEFAULT '',
                total_duration REAL DEFAULT 0,
                success INTEGER DEFAULT 0,
                steps_count INTEGER DEFAULT 0,
                steps_succeeded INTEGER DEFAULT 0,
                llm_total_tokens INTEGER DEFAULT 0,
                llm_total_cost REAL DEFAULT 0,
                created_at TEXT,
                completed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS step_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                step_name TEXT NOT NULL,
                duration_seconds REAL DEFAULT 0,
                success INTEGER DEFAULT 1,
                error TEXT,
                details_json TEXT,
                FOREIGN KEY (job_id) REFERENCES jobs(job_id)
            );

            CREATE TABLE IF NOT EXISTS llm_calls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                step_name TEXT NOT NULL,
                model TEXT,
                prompt_tokens INTEGER DEFAULT 0,
                completion_tokens INTEGER DEFAULT 0,
                cost_usd REAL DEFAULT 0,
                purpose TEXT DEFAULT '',
                FOREIGN KEY (job_id) REFERENCES jobs(job_id)
            );
        """)
    finally:
        conn.close()


def save_job(db_path: Path, metrics: JobMetrics) -> None:
    """Save job metrics to the analytics database."""
    try:
        init_db(db_path)
        conn = sqlite3.connect(db_path)
        try:
            # Upsert job
            conn.execute(
                """INSERT OR REPLACE INTO jobs
                   (job_id, source_url, video_duration, video_resolution,
                    total_duration, success, steps_count, steps_succeeded,
                    llm_total_tokens, llm_total_cost, created_at, completed_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    metrics.job_id,
                    metrics.source_url,
                    metrics.video_duration_seconds,
                    metrics.video_resolution,
                    round(metrics.total_duration_seconds, 2),
                    1 if metrics.success else 0,
                    len(metrics.steps),
                    sum(1 for s in metrics.steps if s.success),
                    metrics.total_tokens,
                    round(metrics.total_cost_usd, 6),
                    metrics.created_at,
                    metrics.completed_at,
                ),
            )

            # Delete old step/llm data for this job (in case of re-run)
            conn.execute("DELETE FROM step_metrics WHERE job_id = ?", (metrics.job_id,))
            conn.execute("DELETE FROM llm_calls WHERE job_id = ?", (metrics.job_id,))

            # Insert steps
            for step in metrics.steps:
                conn.execute(
                    """INSERT INTO step_metrics
                       (job_id, step_name, duration_seconds, success, error, details_json)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        metrics.job_id,
                        step.name,
                        round(step.duration_seconds, 2),
                        1 if step.success else 0,
                        step.error,
                        json.dumps(step.details) if step.details else None,
                    ),
                )

            # Insert LLM calls
            for call in metrics.llm_calls:
                conn.execute(
                    """INSERT INTO llm_calls
                       (job_id, step_name, model, prompt_tokens, completion_tokens,
                        cost_usd, purpose)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        metrics.job_id,
                        call.step,
                        call.model,
                        call.prompt_tokens,
                        call.completion_tokens,
                        round(call.cost_usd, 6),
                        call.purpose,
                    ),
                )

            conn.commit()
        finally:
            conn.close()
    except Exception as e:
        logger.debug(f"  Failed to save analytics: {e}")


def get_job(db_path: Path, job_id: str) -> dict | None:
    """Get detailed metrics for a single job."""
    if not db_path.exists():
        return None

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        job = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        if not job:
            return None

        steps = conn.execute(
            "SELECT * FROM step_metrics WHERE job_id = ? ORDER BY id", (job_id,)
        ).fetchall()

        llm = conn.execute(
            "SELECT * FROM llm_calls WHERE job_id = ? ORDER BY id", (job_id,)
        ).fetchall()

        return {
            "job": dict(job),
            "steps": [dict(s) for s in steps],
            "llm_calls": [dict(c) for c in llm],
        }
    finally:
        conn.close()


def get_summary(db_path: Path, limit: int = 10) -> dict:
    """Get aggregate analytics summary."""
    if not db_path.exists():
        return {"total_jobs": 0, "recent_jobs": [], "step_averages": []}

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        # Overall stats
        row = conn.execute("""
            SELECT
                COUNT(*) as total_jobs,
                SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) as successful,
                SUM(video_duration) as total_video_duration,
                SUM(total_duration) as total_pipeline_duration,
                SUM(llm_total_cost) as total_llm_cost,
                SUM(llm_total_tokens) as total_llm_tokens
            FROM jobs
        """).fetchone()
        overall = dict(row)

        # Recent jobs
        recent = conn.execute(
            """SELECT job_id, source_url, video_duration, total_duration,
                      success, steps_count, steps_succeeded,
                      llm_total_tokens, llm_total_cost, created_at
               FROM jobs ORDER BY created_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()

        # Step averages
        step_avgs = conn.execute("""
            SELECT
                step_name,
                COUNT(*) as runs,
                ROUND(AVG(duration_seconds), 1) as avg_duration,
                ROUND(MAX(duration_seconds), 1) as max_duration,
                ROUND(MIN(duration_seconds), 1) as min_duration,
                SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) as successes
            FROM step_metrics
            GROUP BY step_name
            ORDER BY avg_duration DESC
        """).fetchall()

        return {
            "overall": overall,
            "recent_jobs": [dict(r) for r in recent],
            "step_averages": [dict(s) for s in step_avgs],
        }
    finally:
        conn.close()


def export_csv(db_path: Path, output_path: Path) -> int:
    """Export jobs table to CSV. Returns row count."""
    if not db_path.exists():
        return 0

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC").fetchall()
        if not rows:
            return 0

        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            for row in rows:
                writer.writerow(dict(row))

        return len(rows)
    finally:
        conn.close()


def export_json(db_path: Path, output_path: Path) -> int:
    """Export jobs table to JSON. Returns row count."""
    if not db_path.exists():
        return 0

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC").fetchall()
        if not rows:
            return 0

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump([dict(r) for r in rows], f, indent=2, ensure_ascii=False)

        return len(rows)
    finally:
        conn.close()


def clear_db(db_path: Path) -> int:
    """Delete all analytics data. Returns deleted job count."""
    if not db_path.exists():
        return 0

    conn = sqlite3.connect(db_path)
    try:
        count = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        conn.executescript("""
            DELETE FROM llm_calls;
            DELETE FROM step_metrics;
            DELETE FROM jobs;
        """)
        return count
    finally:
        conn.close()

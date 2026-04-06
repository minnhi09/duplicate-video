"""CLI stats command — analytics dashboard and export."""

import json
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.utils.analytics_db import clear_db, export_csv, export_json, get_job, get_summary

console = Console()


def run_stats(args) -> None:
    """Handle the `stats` subcommand."""
    db_path = Path(getattr(args, "db_path", "analytics.db"))

    if getattr(args, "clear", False):
        _handle_clear(db_path)
        return

    export_format = getattr(args, "export", None)
    if export_format:
        _handle_export(db_path, export_format)
        return

    job_id = getattr(args, "job", None)
    if job_id:
        _show_job_detail(db_path, job_id)
        return

    _show_dashboard(db_path)


def _show_dashboard(db_path: Path) -> None:
    """Show aggregate analytics dashboard."""
    if not db_path.exists():
        console.print("[dim]No analytics data yet. Run a pipeline first.[/dim]")
        return

    data = get_summary(db_path)
    overall = data.get("overall", {})
    total_jobs = overall.get("total_jobs", 0)

    if total_jobs == 0:
        console.print("[dim]No analytics data yet. Run a pipeline first.[/dim]")
        return

    # Overall stats panel
    successful = overall.get("successful", 0)
    rate = (successful / total_jobs * 100) if total_jobs else 0
    total_video = overall.get("total_video_duration", 0) or 0
    total_pipeline = overall.get("total_pipeline_duration", 0) or 0
    total_cost = overall.get("total_llm_cost", 0) or 0
    total_tokens = overall.get("total_llm_tokens", 0) or 0

    stats_lines = [
        f"Total jobs:      {total_jobs}",
        f"Success rate:    {rate:.1f}% ({successful}/{total_jobs})",
        f"Total video:     {_format_duration(total_video)}",
        f"Total pipeline:  {_format_duration(total_pipeline)}",
        f"Total LLM:       {total_tokens:,} tokens • ${total_cost:.4f}",
    ]
    console.print(Panel("\n".join(stats_lines), title="📊 Pipeline Analytics", border_style="blue"))

    # Recent jobs table
    recent = data.get("recent_jobs", [])
    if recent:
        table = Table(title="📈 Recent Jobs", show_lines=False)
        table.add_column("Job ID", style="cyan", min_width=10)
        table.add_column("Video", justify="right")
        table.add_column("Pipeline", justify="right")
        table.add_column("Steps", justify="center")
        table.add_column("LLM Cost", justify="right")
        table.add_column("Status", justify="center")

        for job in recent:
            job_id = job.get("job_id", "")[:10]
            video_dur = _format_duration(job.get("video_duration", 0) or 0)
            pipe_dur = _format_duration(job.get("total_duration", 0) or 0)
            steps = f"{job.get('steps_succeeded', 0)}/{job.get('steps_count', 0)}"
            cost = f"${job.get('llm_total_cost', 0):.4f}"
            status = "✅" if job.get("success") else "❌"
            table.add_row(job_id, video_dur, pipe_dur, steps, cost, status)

        console.print()
        console.print(table)

    # Step averages table
    step_avgs = data.get("step_averages", [])
    if step_avgs:
        table = Table(title="⏱️  Average Step Duration", show_lines=False)
        table.add_column("Step", style="cyan", min_width=14)
        table.add_column("Runs", justify="right")
        table.add_column("Avg", justify="right")
        table.add_column("Max", justify="right")
        table.add_column("Min", justify="right")

        for step in step_avgs:
            table.add_row(
                step.get("step_name", ""),
                str(step.get("runs", 0)),
                f"{step.get('avg_duration', 0):.1f}s",
                f"{step.get('max_duration', 0):.1f}s",
                f"{step.get('min_duration', 0):.1f}s",
            )

        console.print()
        console.print(table)


def _show_job_detail(db_path: Path, job_id: str) -> None:
    """Show detailed metrics for a single job."""
    if not db_path.exists():
        console.print("[red]No analytics database found.[/red]")
        return

    data = get_job(db_path, job_id)
    if not data:
        console.print(f"[red]Job '{job_id}' not found.[/red]")
        return

    job = data["job"]
    steps = data["steps"]
    llm_calls = data["llm_calls"]

    # Job info
    status = "✅ Success" if job.get("success") else "❌ Failed"
    info_lines = [
        f"Job ID:     {job.get('job_id', '')}",
        f"URL:        {job.get('source_url', '')}",
        f"Video:      {_format_duration(job.get('video_duration', 0))} ({job.get('video_resolution', '')})",
        f"Total:      {_format_duration(job.get('total_duration', 0))}",
        f"Status:     {status}",
        f"Created:    {job.get('created_at', '')}",
    ]
    console.print(Panel("\n".join(info_lines), title="📋 Job Detail", border_style="blue"))

    # Steps table
    if steps:
        table = Table(title="Steps", show_lines=False)
        table.add_column("Step", style="cyan", min_width=14)
        table.add_column("Status", justify="center")
        table.add_column("Duration", justify="right")
        table.add_column("Details", style="dim")

        for step in steps:
            status_icon = "✅" if step.get("success") else "❌"
            duration = f"{step.get('duration_seconds', 0):.1f}s"
            details = ""
            if step.get("details_json"):
                try:
                    d = json.loads(step["details_json"])
                    details = ", ".join(f"{k}={v}" for k, v in d.items())
                except (json.JSONDecodeError, TypeError):
                    pass
            if step.get("error"):
                details = f"[red]{step['error'][:60]}[/red]"
            table.add_row(step.get("step_name", ""), status_icon, duration, details)

        console.print()
        console.print(table)

    # LLM calls table
    if llm_calls:
        table = Table(title="LLM Calls", show_lines=False)
        table.add_column("Step", style="cyan")
        table.add_column("Purpose", style="dim")
        table.add_column("Model")
        table.add_column("Tokens", justify="right")
        table.add_column("Cost", justify="right")

        total_tokens = 0
        total_cost = 0.0
        for call in llm_calls:
            tokens = (call.get("prompt_tokens", 0) or 0) + (call.get("completion_tokens", 0) or 0)
            cost = call.get("cost_usd", 0) or 0
            total_tokens += tokens
            total_cost += cost
            table.add_row(
                call.get("step_name", ""),
                call.get("purpose", ""),
                call.get("model", ""),
                f"{tokens:,}",
                f"${cost:.4f}",
            )

        table.add_row("", "", "[bold]Total[/bold]", f"[bold]{total_tokens:,}[/bold]", f"[bold]${total_cost:.4f}[/bold]")
        console.print()
        console.print(table)


def _handle_export(db_path: Path, fmt: str) -> None:
    """Export analytics data to file."""
    if not db_path.exists():
        console.print("[red]No analytics database found.[/red]")
        return

    if fmt == "csv":
        output_path = Path("analytics_export.csv")
        count = export_csv(db_path, output_path)
        console.print(f"Exported {count} jobs to {output_path}")
    elif fmt == "json":
        output_path = Path("analytics_export.json")
        count = export_json(db_path, output_path)
        console.print(f"Exported {count} jobs to {output_path}")
    else:
        console.print(f"[red]Unknown format: {fmt}. Use 'csv' or 'json'.[/red]")


def _handle_clear(db_path: Path) -> None:
    """Clear all analytics data."""
    count = clear_db(db_path)
    if count:
        console.print(f"Cleared {count} jobs from analytics database.")
    else:
        console.print("[dim]No analytics data to clear.[/dim]")


def _format_duration(seconds: float) -> str:
    """Format seconds into human-readable duration."""
    if not seconds:
        return "0s"
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    mins, secs = divmod(seconds, 60)
    if mins < 60:
        return f"{mins}m {secs:02d}s"
    hours, mins = divmod(mins, 60)
    return f"{hours}h {mins:02d}m"

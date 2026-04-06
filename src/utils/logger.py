"""Logging setup using rich console."""

import logging

from rich.console import Console
from rich.logging import RichHandler

console = Console()


def setup_logger(verbose: bool = False) -> logging.Logger:
    """Configure and return the application logger."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(console=console, rich_tracebacks=True)],
    )
    return logging.getLogger("video-dub")


logger = setup_logger()

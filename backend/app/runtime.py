"""Process-wide runtime switches."""
import os


def preview_mode() -> bool:
    """A safe local preview: no scheduler, push, Claude calls, or calendar writes."""
    return os.getenv("STARSHIP_PREVIEW", "false").strip().lower() == "true"

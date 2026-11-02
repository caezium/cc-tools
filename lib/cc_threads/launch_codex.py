"""Terminal entry point for a handoff already reviewed in Thread Library."""
import sys

from app import Store, Unavailable
from continuation import run_codex

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Start this launcher through Thread Library's handoff preview.")
    try:
        raise SystemExit(run_codex(sys.argv[1], Store))
    except (Unavailable, ValueError, OSError, KeyError, TypeError) as error:
        raise SystemExit(f"Could not continue the saved thread: {error}")

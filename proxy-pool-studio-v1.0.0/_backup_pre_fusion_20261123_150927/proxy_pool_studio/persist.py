"""Session persistence: everything the app held at last close survives a restart.

The proxy pool lives in SQLite on disk already; this module covers the rest
of the session - GUI choices, the last run's results and counters, and the
tail of the log - in a single JSON file next to the executable.

The file is written atomically (tmp + os.replace), and any unreadable or
corrupt state is silently ignored: a restart never crashes because of it.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Optional

STATE_FILENAME = "session_state.json"

logger = logging.getLogger(__name__)


def app_data_dir() -> Path:
    """Everything the app writes lives here - never on the system drive.

    Next to the executable when frozen, in the project root otherwise.
    Brand rule: all code and data stay in the chosen directory; nothing
    is written to C: (no %LocalAppData%, no ~).
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def state_path() -> Path:
    """Next to the executable when frozen, in the project root otherwise."""
    return app_data_dir() / STATE_FILENAME


def save_state(data: dict, path: Optional[Path] = None) -> None:
    """Write the session state atomically; failures only cost the state."""
    target = path if path is not None else state_path()
    tmp = target.with_name(target.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, target)
    except (OSError, TypeError, ValueError) as e:
        logger.warning("failed to save session state to %s: %s", target, e)


def load_state(path: Optional[Path] = None) -> dict:
    """Read the session state; anything unreadable counts as empty."""
    target = path if path is not None else state_path()
    try:
        with open(target, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        if not isinstance(e, FileNotFoundError):
            logger.warning("failed to load session state from %s: %s", target, e)
        return {}
    return data if isinstance(data, dict) else {}

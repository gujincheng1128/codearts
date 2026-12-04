"""Small shared helpers, ported from the Rust utils.rs module."""

from __future__ import annotations

import logging
import os


def pretty_error(e: BaseException) -> str:
    """Join an exception chain the way color-eyre does: cause -> cause -> cause."""
    chain: list[BaseException] = []
    cur: BaseException | None = e
    seen: set[int] = set()
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        chain.append(cur)
        cur = cur.__cause__ or cur.__context__
    return " \u2192 ".join(str(c) for c in chain)


def grouped(number: int) -> str:
    """Group digits in threes with commas: 12480 -> 12,480."""
    digits = str(number)
    out: list[str] = []
    remaining = len(digits)
    for digit in digits:
        out.append(digit)
        remaining -= 1
        if remaining > 0 and remaining % 3 == 0:
            out.append(",")
    return "".join(out)


def plural(count: int, one: str, many: str) -> str:
    return one if count == 1 else many


def clock(seconds: int) -> str:
    """A duration as m:ss or h:mm:ss, growing an hours field only when needed."""
    minutes, sec = divmod(seconds, 60)
    hours, minute = divmod(minutes, 60)
    if hours == 0:
        return f"{minute}:{sec:02d}"
    return f"{hours}:{minute:02d}:{sec:02d}"


def is_container() -> bool:
    """True under Docker/podman, where the output always goes to ./out."""
    if os.name != "posix":
        return False
    return any(os.path.exists(marker) for marker in ("/.dockerenv", "/run/.containerenv"))

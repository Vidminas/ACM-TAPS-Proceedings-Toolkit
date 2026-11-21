"""
Terminal colours
================

ANSI colours for the committee scan and the eRights XML report. They are off
when stdout is not a terminal or when NO_COLOR is set. forced_colors() turns
them on for a block, for example to save the coloured output as an HTML report.

Use the attributes of Colors, for example f"{Colors.RED}text{Colors.RESET}".
Read them when you print: forced_colors() changes them.
"""

import os
import sys
from contextlib import contextmanager

# A bright palette for dark terminals
_CODES = {
    "RESET": "\033[0m",
    "BOLD": "\033[1m",
    "DIM": "\033[38;5;250m",    # light grey, readable on a dark background
    "GREY": "\033[38;5;253m",   # near-white grey
    "RED": "\033[91m",
    "GREEN": "\033[92m",
    "YELLOW": "\033[93m",
    "BLUE": "\033[94m",
    "MAGENTA": "\033[95m",
    "CYAN": "\033[96m",
    "WHITE": "\033[97m",
}


class Colors:
    """The ANSI codes, or empty strings when the colours are off."""


def set_enabled(enabled: bool) -> None:
    for name, code in _CODES.items():
        setattr(Colors, name, code if enabled else "")


@contextmanager
def forced_colors():
    """Turn the colours on for a block, then restore the previous state."""
    was_enabled = bool(Colors.RESET)
    set_enabled(True)
    try:
        yield
    finally:
        set_enabled(was_enabled)


def enabled_by_default() -> bool:
    return not os.environ.get("NO_COLOR") and sys.stdout.isatty()


set_enabled(enabled_by_default())

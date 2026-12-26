"""Terminal theme, layout and text helpers (stdlib only)."""

from __future__ import annotations

import os
import re
import shutil
import sys
import textwrap
from typing import Iterable, Sequence, TextIO

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
CLEAR_SCREEN = "\x1b[2J\x1b[H"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"
ERASE_LINE = "\x1b[2K"

# 256-color codes that work in Termux and virtually every modern terminal.
GREEN = "38;5;46"
BRIGHT_GREEN = "1;38;5;82"
DIM = "38;5;240"
GRAY = "38;5;245"
RED = "1;38;5;196"
YELLOW = "38;5;220"
WHITE = "38;5;255"
CYAN = "38;5;51"


def colors_enabled(stream: TextIO = sys.stdout, no_color: bool = False) -> bool:
    """Return True when ANSI colors should be emitted."""
    if no_color or os.environ.get("NO_COLOR") is not None:
        return False
    if os.environ.get("TERM", "").lower() == "dumb":
        return False
    try:
        return bool(stream.isatty())
    except Exception:
        return False


class Theme:
    """Small wrapper around ANSI styling so every screen can be plain if needed."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled

    def _wrap(self, text: object, codes: str) -> str:
        value = str(text)
        if not self.enabled or not value:
            return value
        return f"\x1b[{codes}m{value}\x1b[0m"

    def green(self, text: object) -> str:
        return self._wrap(text, GREEN)

    def bright(self, text: object) -> str:
        return self._wrap(text, BRIGHT_GREEN)

    def dim(self, text: object) -> str:
        return self._wrap(text, DIM)

    def gray(self, text: object) -> str:
        return self._wrap(text, GRAY)

    def red(self, text: object) -> str:
        return self._wrap(text, RED)

    def yellow(self, text: object) -> str:
        return self._wrap(text, YELLOW)

    def white(self, text: object) -> str:
        return self._wrap(text, WHITE)

    def cyan(self, text: object) -> str:
        return self._wrap(text, CYAN)

    def bold(self, text: object) -> str:
        return self._wrap(text, "1")


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def visible_len(text: str) -> int:
    """Display width approximation good enough for ASCII + block-drawing glyphs."""
    return len(strip_ansi(text))


def _truncate_ansi(text: str, width: int) -> str:
    if width <= 0:
        return ""
    if visible_len(text) <= width:
        return text
    if width == 1:
        return "…"

    target = width - 1
    out: list[str] = []
    seen_escape = False
    used = 0
    index = 0
    length = len(text)
    while index < length and used < target:
        char = text[index]
        if char == "\x1b":
            match = ANSI_RE.match(text, index)
            if match:
                out.append(match.group(0))
                seen_escape = True
                index = match.end()
                continue
        out.append(char)
        used += 1
        index += 1
    out.append("…")
    if seen_escape:
        out.append("\x1b[0m")
    return "".join(out)


def fit_text(text: str, width: int) -> str:
    """Trim styled or plain text so it fits in ``width`` visible columns."""
    if width <= 0:
        return ""
    return _truncate_ansi(str(text), width)


def pad_text(text: str, width: int, align: str = "left") -> str:
    """Pad or trim text to an exact visible width. Keeps ANSI styling."""
    if width <= 0:
        return ""
    clipped = fit_text(text, width)
    extra = width - visible_len(clipped)
    if extra <= 0:
        return clipped
    if align == "right":
        return " " * extra + clipped
    if align == "center":
        left = extra // 2
        return " " * left + clipped + " " * (extra - left)
    return clipped + " " * extra


def center_text(text: str, width: int) -> str:
    clipped = fit_text(text, width)
    left = max(0, (width - visible_len(clipped)) // 2)
    return " " * left + clipped


def wrap_text(text: str, width: int) -> list[str]:
    if width <= 0:
        return []
    if not text:
        return [""]
    return textwrap.wrap(
        text,
        width=width,
        break_long_words=True,
        break_on_hyphens=False,
        replace_whitespace=False,
        drop_whitespace=True,
    ) or [""]


def terminal_size() -> tuple[int, int]:
    size = shutil.get_terminal_size(fallback=(80, 24))
    return max(20, size.columns), max(10, size.lines)


def progress_bar(percent: float, width: int = 18) -> str:
    width = max(1, width)
    clamped = max(0.0, min(100.0, float(percent)))
    filled = int(clamped * width / 100.0 + 0.5)
    return "[" + "█" * filled + "░" * (width - filled) + "]"


def signal_bar(percent: float, width: int = 10) -> str:
    width = max(1, width)
    clamped = max(0.0, min(100.0, float(percent)))
    filled = int(clamped * width / 100.0 + 0.5)
    return "█" * filled + "░" * (width - filled)


def quality_label(percent: float | None) -> str:
    if percent is None:
        return "TIDAK DIKETAHUI"
    if percent >= 80:
        return "SANGAT KUAT"
    if percent >= 60:
        return "KUAT"
    if percent >= 40:
        return "CUKUP"
    if percent >= 20:
        return "LEMAH"
    return "BURUK"


def section_rule(label: str, width: int, theme: Theme) -> str:
    prefix = f"──[ {label} ]"
    remaining = max(0, width - visible_len(prefix))
    return theme.dim(prefix + "─" * remaining)


def framed_lines(
    content_lines: Iterable[str],
    width: int,
    theme: Theme,
    double: bool = False,
    border: str = "green",
) -> list[str]:
    """Draw a box around already-styled lines, keeping every line at ``width``."""
    width = max(12, width)
    inner = width - 4
    if double:
        tl, tr, bl, br, horizontal, vertical = "╔", "╗", "╚", "╝", "═", "║"
    else:
        tl, tr, bl, br, horizontal, vertical = "┌", "┐", "└", "┘", "─", "│"

    painter = getattr(theme, border, theme.green)
    lines = [painter(tl + horizontal * (width - 2) + tr)]
    for raw in content_lines:
        clipped = fit_text(raw, inner)
        spacing = " " * max(0, inner - visible_len(clipped))
        lines.append(painter(vertical) + " " + clipped + spacing + " " + painter(vertical))
    lines.append(painter(bl + horizontal * (width - 2) + br))
    return lines


def signal_color(theme: Theme, percent: float | None) -> str:
    if percent is None:
        return theme.dim
    if percent >= 70:
        return theme.green
    if percent >= 40:
        return theme.yellow
    return theme.red


def security_color(theme: Theme, security: str) -> str:
    upper = (security or "").upper()
    if "WPA3" in upper or "WPA2" in upper:
        return theme.green
    if upper in ("", "TIDAK DIKETAHUI", "?"):
        return theme.dim
    if "WPA" in upper:
        return theme.yellow
    return theme.red

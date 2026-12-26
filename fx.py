"""Reusable terminal animations for KILLER WIFI (stdlib only).

The radar sweep is purely cosmetic, like the rest of the boot animation. It is
used for the auto-detect phase in the boot sequence and while the scanner is
preparing on interactive terminals.
"""

from __future__ import annotations

import math
import time
from typing import Callable, TextIO

from .theme import (
    ERASE_LINE,
    Theme,
    fit_text,
    signal_bar,
    visible_len,
)

TWO_PI = 2.0 * math.pi

# Fixed radar blips as (normalized radius, angle in radians).
RADAR_BLIPS: tuple[tuple[float, float], ...] = (
    (0.62, 0.55),
    (0.78, 2.35),
    (0.52, 3.75),
    (0.86, 5.15),
)


def radar_size(width: int) -> int:
    """Return the odd radar widget width that fits, or 0 for line fallback."""
    try:
        width = int(width)
    except (TypeError, ValueError):
        return 0
    if width < 21:
        return 0
    size = min(35, width)
    if size % 2 == 0:
        size -= 1
    return size


def _top_border(width: int, label: str) -> str:
    tag = f"[ {str(label).strip() or 'RADAR'} ]"
    tag = fit_text(tag, max(1, width - 4))
    fill = max(1, width - 3 - visible_len(tag))
    return "┌─" + tag + "─" * fill + "┐"


def radar_grid(width: int, sweep: float, label: str = "AUTO-DETECT") -> list[str]:
    """Render one plain-text radar frame, or [] if the terminal is too narrow."""
    size = radar_size(width)
    if not size:
        return []
    inner_w = size - 2
    total_rows = 7 if size >= 31 else 5
    inner_h = total_rows - 2
    cx = (inner_w - 1) / 2.0
    cy = (inner_h - 1) / 2.0
    rx = max(1.0, cx)
    ry = max(1.0, cy)
    sweep = float(sweep) % TWO_PI
    center_x = int(round(cx))
    center_y = int(round(cy))

    blips: set[tuple[int, int]] = set()
    for radius, angle in RADAR_BLIPS:
        bx = int(round(cx + math.cos(angle) * radius * rx))
        by = int(round(cy - math.sin(angle) * radius * ry))
        if 0 <= by < inner_h and 0 <= bx < inner_w:
            blips.add((by, bx))

    lines = [_top_border(size, label)]
    for y in range(inner_h):
        cells: list[str] = []
        for x in range(inner_w):
            dx = (x - cx) / rx
            dy = (cy - y) / ry
            radius = math.hypot(dx, dy)
            char = " "
            if radius <= 1.04:
                if x == center_x and y == center_y:
                    char = "◉"
                else:
                    angle = math.atan2(dy, dx) % TWO_PI
                    behind = (sweep - angle) % TWO_PI
                    if behind < 0.42:
                        char = "█"
                    elif behind < 0.85:
                        char = "▒"
                    elif behind < 1.30:
                        char = "░"
                    elif (y, x) in blips:
                        char = "●"
                    elif abs(radius - 1.0) < 0.065 or abs(radius - 0.5) < 0.075:
                        char = "·"
                    elif (abs(dy) < 0.10 and x % 2 == 0) or (abs(dx) < 0.055 and y % 2 == 0):
                        char = "·"
            cells.append(char)
        lines.append("│" + "".join(cells) + "│")
    lines.append("└" + "─" * (size - 2) + "┘")
    return lines


def radar_widget(
    width: int,
    sweep: float,
    theme: Theme,
    label: str = "AUTO-DETECT",
) -> list[str]:
    """Render a styled radar frame at the exact widget width."""
    grid = radar_grid(width, sweep, label)
    if not grid:
        return []
    styled = [theme.dim(grid[0])]
    styled.extend(theme.green(line) for line in grid[1:-1])
    styled.append(theme.dim(grid[-1]))
    return styled


def _paint(out: TextIO, lines: list[str], first: bool, previous: int) -> None:
    if not first and previous:
        out.write(f"\x1b[{previous}A")
    if first:
        out.write("\n".join(lines) + "\n")
    else:
        out.write("".join(ERASE_LINE + line + "\n" for line in lines))


def _sweep_fallback(
    out: TextIO,
    theme: Theme,
    width: int,
    sleep: Callable[[float], None],
    label: str,
    start_text: str,
    done_text: str,
    steps: int,
    frame_delay: float,
    hold: float,
) -> None:
    tag = fit_text(f"[ {label} ]", width)
    track_w = width - visible_len(tag) - 1
    for index in range(steps):
        if track_w >= 1:
            position = int(round((track_w - 1) * index / max(1, steps - 1)))
            track = "─" * position + "●" + "─" * (track_w - 1 - position)
            line = f"{tag} {track}"
        else:
            line = tag
        out.write("\r" + ERASE_LINE + theme.green(fit_text(line, width)))
        out.flush()
        sleep(frame_delay)
    final = fit_text(f"{tag} {done_text}", width)
    out.write("\r" + ERASE_LINE + theme.bright(final) + "\n")
    out.flush()
    sleep(hold)


def radar_sweep(
    out: TextIO,
    theme: Theme,
    width: int,
    *,
    sleep: Callable[[float], None] = time.sleep,
    label: str = "AUTO-DETECT",
    start_text: str = "scanning wireless interfaces",
    done_text: str = "TARGET READY",
    steps: int = 12,
    frame_delay: float = 0.055,
    hold: float = 0.35,
) -> None:
    """Play an in-place radar sweep animation (caller ensures TTY if desired)."""
    width = max(1, int(width))
    steps = max(1, int(steps))
    size = radar_size(width)
    if not size:
        _sweep_fallback(
            out, theme, width, sleep, label, start_text, done_text, steps, frame_delay, hold
        )
        return

    left = max(0, (width - size) // 2)
    prefix = " " * left
    bar_w = 12 if size >= 35 else (8 if size >= 27 else 5)

    def footer(percent: int, text: str, done: bool = False) -> str:
        plain = fit_text(f"{text}  {signal_bar(percent, bar_w)} {percent:3d}%", width)
        padding = " " * max(0, (width - visible_len(plain)) // 2)
        painter = theme.bright if done else theme.white
        return painter(padding + plain)

    previous = 0
    for index in range(steps):
        sweep = TWO_PI * index / steps
        percent = int(100 * (index + 1) / (steps + 1))
        widget = radar_widget(size, sweep, theme, label)
        lines = [prefix + line for line in widget]
        lines.append(footer(percent, start_text))
        _paint(out, lines, first=(index == 0), previous=previous)
        previous = len(lines)
        out.flush()
        sleep(frame_delay)

    widget = radar_widget(size, TWO_PI, theme, label)
    lines = [prefix + line for line in widget]
    lines.append(footer(100, done_text, done=True))
    _paint(out, lines, first=False, previous=previous)
    out.flush()
    sleep(hold)


__all__ = [
    "RADAR_BLIPS",
    "TWO_PI",
    "radar_grid",
    "radar_size",
    "radar_sweep",
    "radar_widget",
]

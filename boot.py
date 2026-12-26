"""Mr Robot-style boot animation for KILLER WIFI.

Every line here is cosmetic. KILLER WIFI does not mount disks, bypass
firewalls, or decrypt keys. The animation is followed by the real Wi-Fi
diagnostic dashboard.
"""

from __future__ import annotations

import random
import sys
import time
from typing import Callable, Optional, TextIO

from .art import get_art
from .fx import radar_sweep
from .models import WifiInfo
from .theme import (
    CLEAR_SCREEN,
    ERASE_LINE,
    HIDE_CURSOR,
    SHOW_CURSOR,
    Theme,
    center_text,
    progress_bar,
)

PREFIX_WIDTH = 28
SPINNER = "|/-\\"
MATRIX_GLYPHS = "01ABCDEF{}[]<>/\\|#$%&@!?*+=;:"

MR_CAPTION = "MR ROBOT // [ fsociety ] // HELLO, FRIEND."
MR_CAPTION_SHORT = "[ fsociety ] // HELLO, FRIEND."
MR_CAPTION_TINY = "HELLO, FRIEND."
WIFI_TAGLINE = "KILLER WIFI // NETWORK RECON & DIAGNOSTIC SUITE"
WIFI_TAGLINE_SHORT = "KILLER WIFI // RECON SUITE"
WIFI_NAME = "KILLER WIFI"


def boot_target_label(info: WifiInfo) -> str:
    """Return a short target label for the boot auto-detect radar."""
    if not info.connected:
        return "NO WI-FI TARGET"
    primary = (info.ssid or info.interface or "WI-FI").strip()
    secondary = (info.ip or info.gateway or "").strip()
    if secondary:
        return f"{primary} // {secondary}"
    return primary


def _caption(width: int, *options: str) -> str:
    """Pick the longest caption that fits the terminal width."""
    for option in options:
        if len(option) <= width:
            return option
    return options[-1]


def boot_log_plain() -> list[str]:
    """Return the persistent boot log exactly as plain text."""
    return [
        "[ fsociety ] initializing payload...",
        f"{'> mounting /dev/sda1':<{PREFIX_WIDTH}}[OK]",
        f"{'> bypassing firewall':<{PREFIX_WIDTH}}{progress_bar(68, 18)} 68%",
        f"{'> decrypting keys...':<{PREFIX_WIDTH}}[ERR_RETRY]",
        f"{'> retry decrypting keys...':<{PREFIX_WIDTH}}[OK]",
    ]


def _line(prefix: str, status: str, theme: Theme) -> str:
    spaced = f"{prefix:<{PREFIX_WIDTH}}" if len(prefix) < PREFIX_WIDTH else prefix + " "
    return theme.dim(spaced) + status


def _write_centered(out: TextIO, line: str, width: int) -> None:
    out.write(center_text(line, width) + "\n")


def _print_static_intro(out: TextIO, theme: Theme, width: int) -> None:
    for line in boot_log_plain()[:2]:
        if line.startswith("[ fsociety ]"):
            out.write(theme.green("[ fsociety ]") + theme.white(" initializing payload...") + "\n")
        else:
            prefix = "> mounting /dev/sda1"
            out.write(_line(prefix, theme.green("[OK]"), theme) + "\n")

    firewall = "> bypassing firewall"
    out.write(
        _line(
            firewall,
            theme.green(progress_bar(68, 18)) + " " + theme.yellow("68%"),
            theme,
        )
        + "\n"
    )
    out.write(_line("> decrypting keys...", theme.red("[ERR_RETRY]"), theme) + "\n")
    out.write(_line("> retry decrypting keys...", theme.green("[OK]"), theme) + "\n")
    out.write(theme.green("> payload ready.") + "\n\n")

    for line in get_art("mr_robot", width):
        _write_centered(out, theme.green(line), width)
    _write_centered(
        out,
        theme.red(_caption(width, MR_CAPTION, MR_CAPTION_SHORT, MR_CAPTION_TINY)),
        width,
    )
    out.write("\n")
    for line in get_art("killer_wifi", width):
        _write_centered(out, theme.red(line), width)
    _write_centered(
        out,
        theme.green(_caption(width, WIFI_TAGLINE, WIFI_TAGLINE_SHORT, WIFI_NAME)),
        width,
    )
    out.write("\n")


def _animate_logs(
    out: TextIO,
    theme: Theme,
    sleep: Callable[[float], None],
) -> None:
    # 1) Typed welcome line.
    out.write(theme.green("[ fsociety ]"))
    out.flush()
    for char in " initializing payload...":
        out.write(theme.white(char))
        out.flush()
        sleep(0.018)
    out.write("\n")
    sleep(0.15)

    # 2) mounting /dev/sda1 -> [OK]
    label = "> mounting /dev/sda1"
    for index in range(7):
        out.write("\r" + theme.dim(f"{label:<{PREFIX_WIDTH}}") + theme.yellow(SPINNER[index % 4]) + ERASE_LINE)
        out.flush()
        sleep(0.055)
    out.write("\r" + _line(label, theme.green("[OK]"), theme) + ERASE_LINE + "\n")
    sleep(0.15)

    # 3) bypassing firewall -> holds at 68% just like the requested boot line.
    label = "> bypassing firewall"
    for percent in (6, 14, 22, 30, 38, 46, 54, 61, 68):
        out.write(
            "\r"
            + theme.dim(f"{label:<{PREFIX_WIDTH}}")
            + theme.green(progress_bar(percent, 18))
            + " "
            + theme.yellow(f"{percent}%")
            + ERASE_LINE
        )
        out.flush()
        sleep(0.05)
    sleep(0.32)

    # Then let the same bar finish as a harmless visual flourish.
    for percent in (76, 84, 92, 100):
        out.write(
            "\r"
            + theme.dim(f"{label:<{PREFIX_WIDTH}}")
            + theme.green(progress_bar(percent, 18))
            + " "
            + theme.yellow(f"{percent}%")
            + ERASE_LINE
        )
        out.flush()
        sleep(0.055)
    out.write("\r" + _line(label, theme.green("[OK]"), theme) + ERASE_LINE + "\n")
    sleep(0.12)

    # 4) decrypting keys -> [ERR_RETRY], then retry -> [OK]
    label = "> decrypting keys..."
    for index in range(7):
        out.write("\r" + theme.dim(f"{label:<{PREFIX_WIDTH}}") + theme.yellow(SPINNER[index % 4]) + ERASE_LINE)
        out.flush()
        sleep(0.05)
    out.write("\r" + _line(label, theme.red("[ERR_RETRY]"), theme) + ERASE_LINE + "\n")
    sleep(0.3)

    retry = "> retry decrypting keys..."
    for index in range(10):
        out.write("\r" + theme.dim(f"{retry:<{PREFIX_WIDTH}}") + theme.yellow(SPINNER[index % 4]) + ERASE_LINE)
        out.flush()
        sleep(0.045)
    out.write("\r" + _line(retry, theme.green("[OK]"), theme) + ERASE_LINE + "\n")
    sleep(0.12)

    out.write(theme.green("> payload ready.") + theme.dim("  // entering fsociety shell") + "\n")
    out.flush()
    sleep(0.3)


def _matrix_rain(
    out: TextIO,
    width: int,
    height: int,
    sleep: Callable[[float], None],
    rng: random.Random,
    duration: float = 0.7,
) -> None:
    cols = max(20, min(width - 1, 100))
    rows = max(5, min(height - 1, 18))
    shades = ("38;5;22", "38;5;28", "38;5;34", "38;5;40", "38;5;46", "1;38;5;82")
    frames = max(5, int(duration * 13))
    frame_time = duration / frames
    glyphs = MATRIX_GLYPHS
    for _ in range(frames):
        parts = [CLEAR_SCREEN]
        for _row in range(rows):
            row_chars: list[str] = []
            for _col in range(cols):
                if rng.random() < 0.26:
                    code = shades[rng.randrange(len(shades))]
                    row_chars.append(f"\x1b[{code}m{rng.choice(glyphs)}")
                else:
                    row_chars.append(" ")
            parts.append("".join(row_chars).rstrip() + "\x1b[0m\n")
        out.write("".join(parts))
        out.flush()
        sleep(frame_time)


def _glitch_reveal(
    out: TextIO,
    lines: list[str],
    theme: Theme,
    width: int,
    sleep: Callable[[float], None],
    rng: random.Random,
    *,
    cycles: int = 5,
    frame_delay: float = 0.065,
    final_style: Optional[Callable[[object], str]] = None,
    hold: float = 0.0,
) -> None:
    final_style = final_style or theme.bright
    palette = [theme.green, theme.bright, theme.red, theme.dim, theme.white] if theme.enabled else [lambda x: str(x)]
    glitch_chars = "01#@%&$!?/\\<>[]{}*+=;:"
    art_w = max((len(line) for line in lines), default=0)
    left = max(0, (width - art_w) // 2)
    top_pad = 1 if width >= 60 else 0

    for step in range(cycles + 1):
        out.write(CLEAR_SCREEN + "\n" * top_pad)
        if step == cycles:
            for line in lines:
                out.write(" " * left + final_style(line) + "\n")
        else:
            for line in lines:
                chars = list(line)
                non_space = [i for i, char in enumerate(chars) if char != " "]
                corrupt = max(1, len(non_space) // 18)
                for _ in range(min(corrupt, len(non_space))):
                    chars[rng.choice(non_space)] = rng.choice(glitch_chars)
                painter = palette[rng.randrange(len(palette))]
                out.write(" " * left + painter("".join(chars)) + "\n")
        out.flush()
        sleep(frame_delay if step < cycles else hold)


def _write_centered_typed(
    out: TextIO,
    plain: str,
    width: int,
    theme: Theme,
    style: Callable[[object], str],
    sleep: Callable[[float], None],
    delay: float = 0.018,
) -> None:
    left = max(0, (width - len(plain)) // 2)
    out.write(" " * left)
    out.flush()
    for char in plain:
        out.write(style(char))
        out.flush()
        sleep(delay)
    out.write("\n")
    out.flush()


def run_boot(
    theme: Theme,
    width: int = 80,
    animate: bool = True,
    out: TextIO = sys.stdout,
    sleep: Callable[[float], None] = time.sleep,
    height: int = 24,
    random_seed: Optional[int] = None,
    target: Optional[str] = None,
) -> None:
    """Play the boot sequence.

    animate=False prints a static version (used by --fast and non-TTY output).
    animate=True expects a real terminal; it hides the cursor temporarily and
    always restores it, even on Ctrl+C. When target is given, the auto-detect
    radar phase finishes on that target instead of the generic ready message.
    """
    width = max(20, int(width))
    if not animate:
        _print_static_intro(out, theme, width)
        return

    rng = random.Random(random_seed)
    out.write(HIDE_CURSOR)
    out.write(CLEAR_SCREEN)
    out.flush()
    try:
        _animate_logs(out, theme, sleep)
        out.write("\n")
        sleep(0.15)

        if theme.enabled:
            _matrix_rain(out, width, height, sleep, rng, duration=0.7)
        sleep(0.08)

        done_text = f"TARGET: {target}" if target else "TARGET READY"
        radar_sweep(
            out,
            theme,
            width,
            sleep=sleep,
            label="AUTO-DETECT",
            start_text="scanning wireless interfaces",
            done_text=done_text,
            steps=10,
            frame_delay=0.05,
            hold=0.3,
        )
        sleep(0.08)

        mr_art = get_art("mr_robot", width)
        _glitch_reveal(
            out,
            mr_art,
            theme,
            width,
            sleep,
            rng,
            cycles=6,
            frame_delay=0.06,
            final_style=theme.green,
        )
        _write_centered_typed(
            out,
            _caption(width, MR_CAPTION, MR_CAPTION_SHORT, MR_CAPTION_TINY),
            width,
            theme,
            theme.red,
            sleep,
            delay=0.014,
        )
        sleep(0.35)

        killer_art = get_art("killer_wifi", width)
        _glitch_reveal(
            out,
            killer_art,
            theme,
            width,
            sleep,
            rng,
            cycles=5,
            frame_delay=0.055,
            final_style=theme.red,
        )
        _write_centered(
            out,
            theme.green(_caption(width, WIFI_TAGLINE, WIFI_TAGLINE_SHORT, WIFI_NAME)),
            width,
        )
        out.flush()
        sleep(0.45)
    finally:
        out.write(SHOW_CURSOR)
        out.flush()


def boot_sequence_preview(
    theme: Theme,
    width: int = 80,
    animate: bool = True,
    height: int = 24,
    random_seed: Optional[int] = None,
    target: Optional[str] = None,
) -> list[str]:
    """Helper for tests/previews: run boot into a list of output chunks."""
    import io

    buffer = io.StringIO()
    run_boot(
        theme,
        width=width,
        animate=animate,
        out=buffer,
        height=height,
        random_seed=random_seed,
        target=target,
    )
    return buffer.getvalue().splitlines()


__all__ = [
    "boot_log_plain",
    "boot_sequence_preview",
    "boot_target_label",
    "run_boot",
]

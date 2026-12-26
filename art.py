"""Static ASCII/ANSI art used by the boot sequence and screens.

The block art is generated with the classic "ANSI Shadow" and "Mini" FIGlet
fonts (patorjk/figlet.js). We embed the rendered lines so KILLER WIFI has no
runtime dependency on figlet or any font package.
"""

from __future__ import annotations

from .theme import fit_text

# Widths: mr_robot=66, killer_wifi=71, fsociety=62
ANSI_SHADOW: dict[str, list[str]] = {
    "mr_robot": [
        "███╗   ███╗██████╗     ██████╗  ██████╗ ██████╗  ██████╗ ████████╗",
        "████╗ ████║██╔══██╗    ██╔══██╗██╔═══██╗██╔══██╗██╔═══██╗╚══██╔══╝",
        "██╔████╔██║██████╔╝    ██████╔╝██║   ██║██████╔╝██║   ██║   ██║",
        "██║╚██╔╝██║██╔══██╗    ██╔══██╗██║   ██║██╔══██╗██║   ██║   ██║",
        "██║ ╚═╝ ██║██║  ██║    ██║  ██║╚██████╔╝██████╔╝╚██████╔╝   ██║",
        "╚═╝     ╚═╝╚═╝  ╚═╝    ╚═╝  ╚═╝ ╚═════╝ ╚═════╝  ╚═════╝    ╚═╝",
    ],
    "killer_wifi": [
        "██╗  ██╗██╗██╗     ██╗     ███████╗██████╗     ██╗    ██╗██╗███████╗██╗",
        "██║ ██╔╝██║██║     ██║     ██╔════╝██╔══██╗    ██║    ██║██║██╔════╝██║",
        "█████╔╝ ██║██║     ██║     █████╗  ██████╔╝    ██║ █╗ ██║██║█████╗  ██║",
        "██╔═██╗ ██║██║     ██║     ██╔══╝  ██╔══██╗    ██║███╗██║██║██╔══╝  ██║",
        "██║  ██╗██║███████╗███████╗███████╗██║  ██║    ╚███╔███╔╝██║██║     ██║",
        "╚═╝  ╚═╝╚═╝╚══════╝╚══════╝╚══════╝╚═╝  ╚═╝     ╚══╝╚══╝ ╚═╝╚═╝     ╚═╝",
    ],
    "fsociety": [
        "███████╗███████╗ ██████╗  ██████╗██╗███████╗████████╗██╗   ██╗",
        "██╔════╝██╔════╝██╔═══██╗██╔════╝██║██╔════╝╚══██╔══╝╚██╗ ██╔╝",
        "█████╗  ███████╗██║   ██║██║     ██║█████╗     ██║    ╚████╔╝",
        "██╔══╝  ╚════██║██║   ██║██║     ██║██╔══╝     ██║     ╚██╔╝",
        "██║     ███████║╚██████╔╝╚██████╗██║███████╗   ██║      ██║",
        "╚═╝     ╚══════╝ ╚═════╝  ╚═════╝╚═╝╚══════╝   ╚═╝      ╚═╝",
    ],
}

# Widths: mr_robot=37, killer_wifi=49, fsociety=36
MINI: dict[str, list[str]] = {
    "mr_robot": [
        "        _      _    _    _    _   ___",
        " |\\/|  |_)    |_)  / \\  |_)  / \\   |",
        " |  |  | \\    | \\  \\_/  |_)  \\_/   |",
    ],
    "killer_wifi": [
        "     ___           _   _             ___   _  ___",
        " |/   |   |   |   |_  |_)    \\    /   |   |_   |",
        " |\\  _|_  |_  |_  |_  | \\     \\/\\/   _|_  |   _|_",
    ],
    "fsociety": [
        "  _   __   _    _  ___   _  ___",
        " |_  (_   / \\  /    |   |_   |   \\_/",
        " |   __)  \\_/  \\_  _|_  |_   |    |",
    ],
}

_NAMES = {
    "mr_robot": "MR ROBOT",
    "killer_wifi": "KILLER WIFI",
    "fsociety": "FSOCIETY",
}


def art_width(lines: list[str]) -> int:
    return max((len(line) for line in lines), default=0)


def _fallback(name: str, width: int) -> list[str]:
    title = _NAMES.get(name, name.upper())
    spaced = " ".join(title)
    if len(spaced) + 4 <= width:
        border = "═" * (len(spaced) + 2)
        return [f"╔{border}╗", f"║ {spaced} ║", f"╚{border}╝"]
    return [fit_text(title, max(1, width))]


def get_art(name: str, width: int) -> list[str]:
    """Pick the largest art variant that fits ``width`` columns."""
    width = max(1, int(width))
    options = (
        ANSI_SHADOW.get(name),
        MINI.get(name),
    )
    for candidate in options:
        if candidate and art_width(candidate) <= width:
            return list(candidate)
    return _fallback(name, width)

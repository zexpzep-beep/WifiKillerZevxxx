"""CLI entry point and interactive menu for KILLER WIFI."""

from __future__ import annotations

import argparse
import json
import os
import select
import sys
import termios
import time
import tty
from typing import Any, Callable, Optional, TextIO

from . import __version__
from .boot import boot_target_label, run_boot
from .demo import (
    DEMO_RSSI_SEQUENCE,
    demo_networks,
    demo_public_ip,
    demo_wifi_info,
)
from .fx import radar_sweep
from .models import Network, ScanResult, WifiInfo, rssi_to_percent
from .netcheck import (
    fetch_public_ip,
    run_audit,
    run_ping_suite,
)
from .screens import (
    render_audit,
    render_dashboard,
    render_help,
    render_info,
    render_monitor_header,
    render_monitor_line,
    render_ping,
    render_public_ip,
    render_scan_result,
)
from .system import System
from .theme import (
    CLEAR_SCREEN,
    SHOW_CURSOR,
    Theme,
    colors_enabled,
    terminal_size,
    wrap_text,
)
from .wifi import detect_wifi, match_network, scan_networks


class AppState:
    """Holds the detection/scan cache for one interactive session."""

    def __init__(self, demo: bool = False, system: Optional[System] = None) -> None:
        self.demo = demo
        self.system = system or System()
        self._scan_cache: list[Network] = []
        self._scan_result: Optional[ScanResult] = None

    def detect(self) -> WifiInfo:
        if self.demo:
            return demo_wifi_info()
        info = detect_wifi(self.system)
        if self._scan_cache:
            matched = match_network(self._scan_cache, info)
            if matched is not None:
                if not info.security and matched.security:
                    info.security = matched.security
                    info.notes = [note for note in info.notes if "belum dicek" not in note]
                if info.signal_percent is None and matched.signal_percent is not None:
                    info.signal_percent = matched.signal_percent
                    if info.rssi is None:
                        info.rssi = matched.rssi
        return info

    def scan(self, info: WifiInfo) -> ScanResult:
        if self.demo:
            result = ScanResult(networks=demo_networks(), error="", source="demo")
            self._remember_scan(result)
            return result
        result = scan_networks(self.system, interface=info.interface)
        if result.networks:
            self._remember_scan(result)
        return result

    def _remember_scan(self, result: ScanResult) -> None:
        self._scan_cache = list(result.networks)
        self._scan_result = result


def _wait_for_quit(stdin: TextIO, fd: Optional[int], wait_seconds: float) -> bool:
    """Wait for up to wait_seconds; return True if q/Q/Esc/Ctrl+C is pressed."""
    if wait_seconds <= 0:
        return False
    if fd is None:
        time.sleep(wait_seconds)
        return False
    deadline = time.monotonic() + wait_seconds
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        try:
            ready, _, _ = select.select([fd], [], [], remaining)
        except (OSError, ValueError):
            time.sleep(min(remaining, 0.1))
            return False
        if not ready:
            return False
        try:
            char = os.read(fd, 1)
        except OSError:
            return False
        if not char:
            return True
        if char in (b"q", b"Q", b"\x03", b"\x1b"):
            return True


def run_monitor_loop(
    theme: Theme,
    out: TextIO,
    *,
    demo: bool = False,
    initial: Optional[WifiInfo] = None,
    refresh_fn: Optional[Callable[[], WifiInfo]] = None,
    interval: float = 1.0,
    duration: Optional[float] = None,
    stdin: Optional[TextIO] = None,
    demo_sequence: Optional[list[int]] = None,
) -> None:
    """Live signal monitor. Press q to stop; non-TTY runs auto-stop."""
    stdin = stdin or sys.stdin
    stdin_is_tty = bool(getattr(stdin, "isatty", lambda: False)())
    stdout_is_tty = bool(getattr(out, "isatty", lambda: False)())
    if duration is None and not stdin_is_tty:
        duration = 2.2

    fd: Optional[int] = None
    old_attrs: Any = None
    if stdin_is_tty:
        try:
            fd = stdin.fileno()
            old_attrs = termios.tcgetattr(fd)
            tty.setcbreak(fd)
        except Exception:
            fd = None
            old_attrs = None

    sequence = list(demo_sequence or DEMO_RSSI_SEQUENCE)
    rssi = initial.rssi if initial is not None else None
    percent = initial.signal_percent if initial is not None else None
    start = time.monotonic()
    iteration = 0
    try:
        while True:
            if duration is not None and iteration > 0 and time.monotonic() - start >= duration:
                break
            if demo:
                rssi = sequence[iteration % len(sequence)]
                percent = rssi_to_percent(rssi)
            elif iteration > 0 and refresh_fn is not None and not demo:
                fresh = refresh_fn()
                if fresh is not None:
                    rssi = fresh.rssi
                    percent = fresh.signal_percent
                    if percent is None and rssi is not None:
                        percent = rssi_to_percent(rssi)

            line = render_monitor_line(rssi, percent, theme, demo=demo)
            if stdout_is_tty:
                out.write("\r" + line + "\x1b[K")
            else:
                out.write(line + "\n")
            out.flush()
            iteration += 1

            wait_for = interval
            if duration is not None:
                remaining = duration - (time.monotonic() - start)
                if remaining <= 0:
                    break
                wait_for = min(wait_for, remaining)
            if _wait_for_quit(stdin, fd, wait_for):
                break
        out.write("\n")
        out.flush()
    finally:
        if old_attrs is not None and fd is not None:
            try:
                termios.tcsetattr(fd, termios.TCSADRAIN, old_attrs)
            except Exception:
                pass


class KillerWifiApp:
    def __init__(
        self,
        demo: bool = False,
        theme: Optional[Theme] = None,
        output: Optional[TextIO] = None,
        input_fn: Callable[[str], str] = input,
        state: Optional[AppState] = None,
        clear: bool = True,
        stdin: Optional[TextIO] = None,
    ) -> None:
        self.demo = demo
        self.theme = theme or Theme()
        self.out = output or sys.stdout
        self.input_fn = input_fn
        self.stdin = stdin or sys.stdin
        self.state = state or AppState(demo=demo)
        self.out_is_tty = bool(getattr(self.out, "isatty", lambda: False)())
        self.clear_enabled = bool(clear and self.out_is_tty)

    # -- low-level helpers -------------------------------------------------

    def _width(self) -> int:
        return terminal_size()[0]

    def _clear(self) -> None:
        if self.clear_enabled:
            self.out.write(CLEAR_SCREEN)
            self.out.flush()

    def _write_line(self, text: str = "") -> None:
        self.out.write(text + "\n")
        self.out.flush()

    def _pause(self) -> None:
        if not getattr(self.stdin, "isatty", lambda: False)():
            return
        try:
            self.input_fn(self.theme.dim("\n  [enter] kembali ke dashboard..."))
        except EOFError:
            pass

    def _simple_action(self, render_fn: Callable[[], str]) -> None:
        self._clear()
        self._write_line(render_fn())

    def _progress_action(
        self,
        message: str,
        compute_fn: Callable[[], Any],
        render_fn: Callable[[Any], str],
    ) -> None:
        self._clear()
        self._write_line(self.theme.dim("  [*] " + message))
        value = compute_fn()
        self._clear()
        if not self.clear_enabled:
            self._write_line()
        self._write_line(render_fn(value))

    # -- actions -----------------------------------------------------------

    def _action_scan(self, info: WifiInfo) -> None:
        width = self._width()
        if self.out_is_tty:
            self._clear()
            radar_sweep(
                self.out,
                self.theme,
                width,
                sleep=time.sleep,
                label="SCAN",
                start_text="menyapu channel sekitar...",
                done_text="memeriksa hasil scan...",
                steps=10,
                frame_delay=0.05,
                hold=0.25,
            )
            result = self.state.scan(info)
            self._clear()
            self._write_line(render_scan_result(result, info, self.theme, width, self.demo))
            return
        self._progress_action(
            "Memindai jaringan sekitar...",
            lambda: self.state.scan(info),
            lambda result: render_scan_result(result, info, self.theme, width, self.demo),
        )

    def _action_audit(self, info: WifiInfo) -> None:
        width = self._width()

        def compute() -> tuple[Any, WifiInfo]:
            current = self.state.detect()
            scan_result = self.state.scan(current)
            report = run_audit(current, scan_result, self.state.system, demo=self.demo)
            display_info = self.state.detect()
            return report, display_info

        self._progress_action(
            "Mengumpulkan data scan, gateway, dan DNS...",
            compute,
            lambda pair: render_audit(pair[0], pair[1], self.theme, width, self.demo),
        )

    def _action_ping(self, info: WifiInfo) -> None:
        width = self._width()
        self._progress_action(
            "Menguji gateway dan DNS (3 paket per target)...",
            lambda: run_ping_suite(info, self.state.system, demo=self.demo),
            lambda results: render_ping(results, self.theme, width, self.demo),
        )

    def _action_public_ip(self) -> None:
        width = self._width()

        def compute() -> tuple[Any, str]:
            if self.demo:
                return demo_public_ip(), ""
            return fetch_public_ip(timeout=8.0)

        self._progress_action(
            "Menghubungi ipinfo.io...",
            compute,
            lambda pair: render_public_ip(pair[0], pair[1], self.theme, width, self.demo),
        )

    def _action_monitor(self, info: WifiInfo) -> bool:
        """Return True when the dashboard should pause before returning."""
        width = self._width()
        self._clear()
        self._write_line(render_monitor_header(info, self.theme, width, self.demo))
        if self.demo:
            run_monitor_loop(
                self.theme,
                self.out,
                demo=True,
                initial=info,
                interval=1.0,
                stdin=self.stdin,
            )
            return False
        if info.rssi is None and info.signal_percent is None:
            self._write_line(
                self.theme.yellow(
                    "  [!] RSSI belum tersedia. Pasang Termux:API + izin Lokasi, atau jalankan di Linux dengan /proc/net/wireless."
                )
            )
            return True
        run_monitor_loop(
            self.theme,
            self.out,
            demo=False,
            initial=info,
            refresh_fn=self.state.detect,
            interval=1.0,
            stdin=self.stdin,
        )
        return False

    def _handle_choice(self, choice: str, info: WifiInfo) -> bool:
        if choice == "1":
            self._simple_action(
                lambda: render_info(self.state.detect(), self.theme, self._width(), self.demo)
            )
            return True
        if choice == "2":
            self._action_scan(info)
            return True
        if choice == "3":
            self._action_audit(info)
            return True
        if choice == "4":
            self._action_ping(info)
            return True
        if choice == "5":
            self._action_public_ip()
            return True
        if choice == "6":
            return self._action_monitor(info)
        if choice == "7":
            self._simple_action(lambda: render_help(self.theme, self._width()))
            return True
        self._simple_action(
            lambda: self.theme.red(f"  [!] Pilihan '{choice}' tidak dikenal. Gunakan angka 0-7.")
        )
        return True

    # -- main loop ---------------------------------------------------------

    def run(self) -> int:
        while True:
            try:
                info = self.state.detect()
                self._clear()
                self._write_line(render_dashboard(info, self.theme, self._width(), self.demo))
                raw = self.input_fn(self.theme.bright("  killer-wifi > "))
                if not getattr(self.stdin, "isatty", lambda: False)():
                    # Piped stdin does not echo Enter, so keep screens on separate lines.
                    self.out.write("\n")
                    self.out.flush()
            except EOFError:
                self.out.write("\n")
                self.out.flush()
                return 0
            except KeyboardInterrupt:
                self.out.write("\n" + self.theme.dim("  [fsociety] interrupted. goodbye, friend.") + "\n")
                self.out.flush()
                return 130

            choice = raw.strip().lower()
            if choice == "":
                continue  # refresh dashboard
            if choice in ("0", "8", "q", "quit", "exit", "keluar"):
                self._write_line()
                self._write_line(
                    "  " + self.theme.green("[ fsociety ]") + self.theme.dim(" connection closed. goodbye, friend.")
                )
                self._write_line()
                return 0

            try:
                needs_pause = self._handle_choice(choice, info)
            except KeyboardInterrupt:
                self.out.write("\n" + self.theme.dim("  [fsociety] interrupted. goodbye, friend.") + "\n")
                self.out.flush()
                return 130
            except Exception as exc:  # keep the TUI alive on unexpected tool errors
                self._clear()
                self._write_line(self.theme.red(f"  [!] Terjadi kesalahan: {exc}"))
                needs_pause = True
            if needs_pause:
                self._pause()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="killer-wifi",
        description=(
            "KILLER WIFI — dashboard bergaya Mr Robot untuk mendeteksi Wi-Fi yang terhubung "
            "dan menjalankan diagnostik/audit keamanan defensif di Termux atau Linux."
        ),
        epilog=(
            "Contoh:\n"
            "  python3 killer_wifi.py                  # boot animasi penuh + dashboard\n"
            "  python3 killer_wifi.py --fast           # boot statis tanpa animasi berat\n"
            "  python3 killer_wifi.py --demo --fast    # pratinjau dengan data simulasi\n"
            "  python3 killer_wifi.py --skip-boot      # langsung ke dashboard\n"
            "  python3 killer_wifi.py --info           # laporan koneksi lalu keluar\n"
            "  python3 killer_wifi.py --json           # JSON untuk skrip\n\n"
            "Batasan aman: tool ini hanya diagnostik. Tidak ada deauth, jammer, cracking, "
            "packet injection, atau bypass firewall. Baris boot hanyalah animasi fiktif."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--fast", action="store_true", help="tampilkan boot statis tanpa animasi berat")
    parser.add_argument("--skip-boot", action="store_true", help="langsung ke dashboard tanpa boot screen")
    parser.add_argument("--demo", action="store_true", help="pakai data simulasi (tidak menyentuh jaringan nyata)")
    parser.add_argument("--no-color", action="store_true", help="matikan warna ANSI")
    parser.add_argument("--info", action="store_true", help="cetak laporan koneksi lalu keluar")
    parser.add_argument("--json", action="store_true", help="cetak info Wi-Fi sebagai JSON lalu keluar")
    parser.add_argument("--version", action="version", version=f"KILLER WIFI {__version__}")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    out = sys.stdout
    is_tty = bool(getattr(out, "isatty", lambda: False)())
    theme = Theme(enabled=colors_enabled(out, no_color=args.no_color))
    system = System()
    state = AppState(demo=args.demo, system=system)

    # Non-interactive outputs never boot; they are safe for pipes and scripting.
    if args.json:
        info = state.detect()
        out.write(json.dumps(info.to_dict(), indent=2, ensure_ascii=False) + "\n")
        out.flush()
        return 0
    if args.info:
        info = state.detect()
        width = terminal_size()[0] if is_tty else 80
        out.write(render_info(info, theme, width, demo=args.demo) + "\n")
        out.flush()
        return 0

    width, height = terminal_size()
    try:
        if not args.skip_boot:
            animate = bool(is_tty and not args.fast and os.environ.get("TERM", "").lower() != "dumb")
            target: Optional[str] = None
            if animate:
                try:
                    target = boot_target_label(state.detect())
                except Exception:
                    target = None
            run_boot(theme, width=width, animate=animate, out=out, height=height, target=target)
            if is_tty:
                time.sleep(0.2 if animate else 0.9)

        app = KillerWifiApp(
            demo=args.demo,
            theme=theme,
            output=out,
            input_fn=input,
            state=state,
            clear=is_tty,
            stdin=sys.stdin,
        )
        return app.run()
    except KeyboardInterrupt:
        try:
            if is_tty:
                out.write(SHOW_CURSOR)
        except Exception:
            pass
        out.write("\n" + theme.dim("  [fsociety] interrupted. goodbye, friend.") + "\n")
        out.flush()
        return 130
    except BrokenPipeError:
        return 0


__all__ = ["AppState", "KillerWifiApp", "build_parser", "main", "run_monitor_loop"]

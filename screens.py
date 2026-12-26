"""Screen renderers for the KILLER WIFI dashboard, tools and help pages."""

from __future__ import annotations

from typing import Callable, Optional

from .models import (
    AuditReport,
    PingResult,
    PublicIP,
    ScanResult,
    WifiInfo,
)
from .theme import (
    Theme,
    center_text,
    fit_text,
    framed_lines,
    pad_text,
    quality_label,
    section_rule,
    security_color,
    signal_bar,
    signal_color,
    visible_len,
    wrap_text,
)
from .wifi import match_network


def _width(width: int, lo: int = 24, hi: int = 88) -> int:
    return max(lo, min(int(width), hi))


def format_link(info: WifiInfo) -> str:
    parts: list[str] = []
    if info.link_speed_mbps:
        parts.append(f"{info.link_speed_mbps} Mbps")
    if info.frequency_mhz:
        parts.append(f"@ {info.frequency_mhz} MHz")
    return " ".join(parts) if parts else "-"


def _field_line(
    label: str,
    value: str,
    theme: Theme,
    inner: int,
    style: Optional[Callable[[object], str]] = None,
    label_width: int = 9,
) -> str:
    painter = style or theme.white
    label_text = f"  {label:<{label_width}} : "
    available = max(4, inner - len(label_text))
    plain = fit_text(str(value), available)
    return theme.dim(label_text) + painter(plain)


def _wrapped_field(
    label: str,
    value: str,
    theme: Theme,
    width: int,
    style: Optional[Callable[[object], str]] = None,
    label_width: int = 11,
) -> list[str]:
    painter = style or theme.white
    label_text = f"  {label:<{label_width}} : "
    available = max(6, width - len(label_text))
    chunks = wrap_text(str(value) if value not in (None, "") else "-", available)
    lines = [theme.dim(label_text) + painter(chunks[0])]
    for chunk in chunks[1:]:
        lines.append(" " * len(label_text) + painter(chunk))
    return lines


def _paragraph(
    text: str,
    theme: Theme,
    width: int,
    style: Callable[[object], str],
    prefix: str = "  ",
    next_prefix: Optional[str] = None,
    prefix_style: Optional[Callable[[object], str]] = None,
) -> list[str]:
    next_prefix = " " * len(prefix) if next_prefix is None else next_prefix
    available = max(8, width - max(len(prefix), len(next_prefix)))
    chunks = wrap_text(text, available)
    paint_prefix = prefix_style or theme.dim
    lines: list[str] = []
    for index, chunk in enumerate(chunks):
        current_prefix = prefix if index == 0 else next_prefix
        lines.append(paint_prefix(current_prefix) + style(chunk))
    return lines


def _heading(text: str, theme: Theme, width: int, style: Optional[Callable[[object], str]] = None) -> str:
    painter = style or theme.bright
    return painter(fit_text(text, width))


def _signal_text(info: WifiInfo, inner: int) -> str:
    percent = info.signal_percent
    if percent is None:
        return "-"
    available = max(4, inner - len("  SINYAL    : "))
    quality = quality_label(percent)
    rssi_part = f" ({info.rssi} dBm)" if info.rssi is not None else ""
    for bar_width in (10, 8, 6, 4, 3, 2, 1):
        bar = signal_bar(percent, bar_width)
        candidates = (
            f"{bar} {percent}%{rssi_part} {quality}",
            f"{bar} {percent}% {quality}",
            f"{bar} {percent}%",
        )
        for candidate in candidates:
            if len(candidate) <= available:
                return candidate
    return f"{percent}%"


def _target_frame(info: WifiInfo, theme: Theme, width: int, demo: bool = False) -> list[str]:
    inner = width - 4
    content: list[str] = [theme.red("▸ TARGET TERHUBUNG")]

    if not info.connected:
        message = "Tidak ada Wi-Fi terdeteksi. Aktifkan Wi-Fi, lalu tekan Enter untuk deteksi ulang."
        for chunk in wrap_text(message, max(10, inner - 2)):
            content.append(theme.yellow("  " + chunk))
        return framed_lines(content, width, theme, double=False, border="green")

    if demo:
        content.append(theme.red("  [DEMO] Data simulasi — bukan jaringan nyata."))

    status_style = theme.green if info.connected else theme.red
    content.append(_field_line("STATUS", "● ONLINE" if info.connected else "○ OFFLINE", theme, inner, status_style))
    content.append(
        _field_line(
            "SSID",
            info.ssid or "(tidak tersedia)",
            theme,
            inner,
            theme.white if info.ssid else theme.yellow,
        )
    )
    content.append(_field_line("BSSID", info.bssid or "-", theme, inner, theme.gray))
    content.append(_field_line("IP LOKAL", info.ip or "-", theme, inner, theme.cyan))
    content.append(_field_line("GATEWAY", info.gateway or "-", theme, inner, theme.white))
    content.append(_field_line("INTERFACE", info.interface or "-", theme, inner, theme.white))

    if info.signal_percent is not None:
        content.append(
            _field_line(
                "SINYAL",
                _signal_text(info, inner),
                theme,
                inner,
                signal_color(theme, info.signal_percent),
            )
        )
    else:
        content.append(_field_line("SINYAL", "-", theme, inner, theme.dim))

    security = (info.security or "").strip()
    if security:
        content.append(_field_line("KEAMANAN", security, theme, inner, security_color(theme, security)))
    else:
        content.append(_field_line("KEAMANAN", "belum dicek (menu 2/3)", theme, inner, theme.yellow))

    link = format_link(info)
    content.append(_field_line("LINK", link, theme, inner, theme.gray if link == "-" else theme.white))

    if not demo and not info.ssid:
        hint = "! SSID belum terbaca. Pastikan Wi-Fi aktif, lalu pasang Termux:API + izin Lokasi (menu 7)."
        for chunk in wrap_text(hint, max(10, inner - 2)):
            content.append(theme.yellow("  " + chunk))

    return framed_lines(content, width, theme, double=False, border="green")


def _menu_cell(number: str, label: str, theme: Theme) -> str:
    return theme.bright(f"[{number}]") + " " + theme.white(label)


def _menu_lines(theme: Theme, width: int) -> list[str]:
    short_items = [
        ("1", "Info Wi-Fi"),
        ("2", "Scan sekitar"),
        ("3", "Audit keamanan"),
        ("4", "Ping & latensi"),
        ("5", "IP publik"),
        ("6", "Monitor sinyal"),
        ("7", "Bantuan/izin"),
        ("0", "Keluar"),
    ]
    long_items = [
        ("1", "Info lengkap Wi-Fi"),
        ("2", "Scan jaringan sekitar"),
        ("3", "Audit keamanan (defensif)"),
        ("4", "Tes ping & latensi"),
        ("5", "Cek IP publik"),
        ("6", "Monitor sinyal real-time"),
        ("7", "Bantuan izin & koneksi"),
        ("0", "Keluar"),
    ]
    if width >= 46:
        column = (width - 4) // 2
        lines: list[str] = []
        for row in range(4):
            left = _menu_cell(*short_items[row * 2], theme)
            right = _menu_cell(*short_items[row * 2 + 1], theme)
            line = "  " + pad_text(left, column) + "  " + pad_text(right, column)
            lines.append(line.rstrip())
        return lines
    return ["  " + fit_text(_menu_cell(number, label, theme), width - 2) for number, label in long_items]


def render_dashboard(info: WifiInfo, theme: Theme, width: int = 80, demo: bool = False) -> str:
    width = _width(width)
    inner = width - 4
    if inner >= 42:
        brand = theme.bright("KILLER WIFI") + theme.dim(" // fsociety network recon suite")
    elif inner >= 23:
        brand = theme.bright("KILLER WIFI") + theme.dim(" // fsociety")
    else:
        brand = theme.bright("KILLER WIFI")
    mode = theme.red("MODE: DEMO") if demo else theme.green("LIVE TARGET")
    if inner >= 28:
        tagline = theme.dim('"Hello, friend."') + "  " + mode
    else:
        tagline = mode
    lines = framed_lines([brand, tagline], width, theme, double=True, border="green")
    lines.extend(_target_frame(info, theme, width, demo=demo))
    lines.append("")
    lines.append("  " + section_rule("TOOLS", width - 2, theme))
    lines.extend(_menu_lines(theme, width))
    return "\n".join(lines)


def render_info(info: WifiInfo, theme: Theme, width: int = 80, demo: bool = False) -> str:
    width = _width(width)
    lines: list[str] = [_heading("  ▸ INFO LENGKAP WI-FI", theme, width, theme.red)]
    inner_width = max(16, width - 4)
    content: list[str] = []
    brand = theme.bright("KILLER WIFI") + theme.dim(" // connection report")
    content.append(fit_text(brand, inner_width))
    if demo:
        content.append(theme.red("[DEMO] Data simulasi — bukan jaringan nyata."))
    content.append("")
    content.append(_field_line("STATUS", "● ONLINE" if info.connected else "○ OFFLINE", theme, inner_width, theme.green if info.connected else theme.red, label_width=10))
    content.append(_field_line("SSID", info.ssid or "(tidak diketahui)", theme, inner_width, theme.white if info.ssid else theme.yellow, label_width=10))
    content.append(_field_line("BSSID", info.bssid or "-", theme, inner_width, theme.gray, label_width=10))
    content.append(_field_line("IP LOKAL", info.ip or "-", theme, inner_width, theme.cyan, label_width=10))
    content.append(_field_line("GATEWAY", info.gateway or "-", theme, inner_width, theme.white, label_width=10))
    content.append(_field_line("INTERFACE", info.interface or "-", theme, inner_width, theme.white, label_width=10))
    rssi_text = f"{info.rssi} dBm" if info.rssi is not None else "-"
    content.append(_field_line("RSSI", rssi_text, theme, inner_width, theme.white, label_width=10))
    if info.signal_percent is not None:
        content.append(
            _field_line(
                "SINYAL",
                _signal_text(info, inner_width),
                theme,
                inner_width,
                signal_color(theme, info.signal_percent),
                label_width=10,
            )
        )
    else:
        content.append(_field_line("SINYAL", "-", theme, inner_width, theme.dim, label_width=10))
    content.append(_field_line("LINK", format_link(info), theme, inner_width, theme.gray if format_link(info) == "-" else theme.white, label_width=10))
    security = (info.security or "").strip()
    content.append(
        _field_line(
            "KEAMANAN",
            security or "belum dicek",
            theme,
            inner_width,
            security_color(theme, security) if security else theme.yellow,
            label_width=10,
        )
    )
    content.append(_field_line("SUMBER", info.source or "-", theme, inner_width, theme.gray, label_width=10))
    content.append("")
    content.append(theme.dim("CATATAN"))
    notes = info.notes or ["Tidak ada catatan tambahan."]
    for note in notes:
        for chunk in wrap_text(note, max(8, inner_width - 4)):
            content.append(theme.dim("  - ") + theme.gray(chunk))
    lines.extend(framed_lines(content, width, theme, double=False, border="green"))
    return "\n".join(fit_text(line, width) for line in lines)


# ---------------------------------------------------------------------------
# Scan
# ---------------------------------------------------------------------------


def render_scan_result(
    result: ScanResult,
    info: WifiInfo,
    theme: Theme,
    width: int = 80,
    demo: bool = False,
) -> str:
    width = _width(width)
    lines: list[str] = [_heading("  ▸ SCAN JARINGAN SEKITAR", theme, width, theme.red)]

    if result.error:
        lines.append("")
        lines.extend(_paragraph("Scan tidak tersedia / gagal:", theme, width, theme.red, prefix="  [!] "))
        lines.extend(_paragraph(result.error, theme, width, theme.gray, prefix="      ", next_prefix="      "))
        return "\n".join(fit_text(line, width) for line in lines)

    if not result.networks:
        lines.append("")
        lines.extend(
            _paragraph(
                "Tidak ada jaringan yang ditemukan. Pastikan Wi-Fi aktif dan izin Lokasi diberikan.",
                theme,
                width,
                theme.yellow,
                prefix="  ",
            )
        )
        return "\n".join(fit_text(line, width) for line in lines)

    networks = list(result.networks)
    matched = match_network(networks, info)
    meta = f"  Sumber: {result.source or '-'}  |  {len(networks)} jaringan"
    if demo:
        meta += "  |  MODE DEMO"
    lines.append(theme.dim(fit_text(meta, width)))
    lines.append("")

    table_w = width - 2
    show_bssid = table_w >= 76
    show_rssi = table_w >= 56
    show_sec = table_w >= 40
    show_signal = table_w >= 28
    bar_w = 5 if table_w >= 64 else (4 if table_w >= 30 else 3)
    sig_w = bar_w + 1 + 4
    sec_w = 13 if table_w >= 64 else 10
    idx_w = 3
    rssi_w = 4
    bssid_w = 17

    # Widths of every column except SSID, plus two-space column gaps.
    column_count = 2 + int(show_signal) + int(show_rssi) + int(show_sec) + int(show_bssid)
    other_w = idx_w + 2 * (column_count - 1)
    if show_signal:
        other_w += sig_w
    if show_rssi:
        other_w += rssi_w
    if show_sec:
        other_w += sec_w
    if show_bssid:
        other_w += bssid_w
    ssid_w = max(4, table_w - other_w)

    header_cells = [pad_text("#", idx_w, "right"), pad_text("SSID", ssid_w)]
    if show_signal:
        header_cells.append(pad_text("SINYAL", sig_w, "right"))
    if show_rssi:
        header_cells.append(pad_text("RSSI", rssi_w, "right"))
    if show_sec:
        header_cells.append(pad_text("KEAMANAN", sec_w))
    if show_bssid:
        header_cells.append(pad_text("BSSID", bssid_w))
    header_line = "  " + "  ".join(theme.dim(cell) for cell in header_cells)
    lines.append(fit_text(header_line.rstrip(), width))
    lines.append("  " + theme.dim("─" * table_w))

    shown = networks[:25]
    for index, net in enumerate(shown, start=1):
        active = net is matched
        index_plain = ("*" if active else " ") + f"{index:>2}"
        index_col = pad_text((theme.bright if active else theme.dim)(index_plain), idx_w)

        ssid_plain = fit_text(net.ssid, ssid_w)
        ssid_col = pad_text((theme.bright if active else theme.white)(ssid_plain), ssid_w)

        columns = [index_col, ssid_col]
        if show_signal:
            if net.signal_percent is not None:
                pct = int(net.signal_percent)
                signal_plain = f"{signal_bar(pct, bar_w)} {pct:3d}%"
                signal_col = pad_text(signal_color(theme, pct)(signal_plain), sig_w, "right")
            else:
                signal_col = pad_text(theme.dim("-"), sig_w, "right")
            columns.append(signal_col)
        if show_rssi:
            if net.rssi is not None:
                columns.append(pad_text(theme.gray(f"{net.rssi:>4}"), rssi_w, "right"))
            else:
                columns.append(pad_text(theme.dim("-"), rssi_w, "right"))
        if show_sec:
            sec_plain = fit_text(net.security or "-", sec_w)
            columns.append(pad_text(security_color(theme, sec_plain)(sec_plain), sec_w))
        if show_bssid:
            bssid_plain = fit_text(net.bssid or "-", bssid_w)
            columns.append(pad_text(theme.gray(bssid_plain), bssid_w))

        row = "  " + "  ".join(columns)
        lines.append(fit_text(row.rstrip(), width))

    lines.append("")
    if len(networks) > len(shown):
        lines.append(theme.dim(f"  … {len(networks) - len(shown)} jaringan lain tidak ditampilkan."))
    if matched is not None:
        lines.append(theme.dim("  * = jaringan yang sedang terhubung"))
    else:
        lines.append(theme.dim("  Jaringan target tidak cocok dengan hasil scan (SSID/BSSID mungkin disembunyikan)."))
    return "\n".join(fit_text(line, width) for line in lines)


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------


def _badge(level: str, theme: Theme) -> str:
    normalized = (level or "INFO").upper()
    if normalized == "OK":
        return theme.green("[ OK ]")
    if normalized == "WARN":
        return theme.yellow("[WARN]")
    if normalized == "RISK":
        return theme.red("[RISK]")
    return theme.cyan("[INFO]")


def _score_color(theme: Theme, score: int) -> Callable[[object], str]:
    if score >= 75:
        return theme.green
    if score >= 60:
        return theme.yellow
    return theme.red


def render_audit(
    report: AuditReport,
    info: WifiInfo,
    theme: Theme,
    width: int = 80,
    demo: bool = False,
) -> str:
    width = _width(width)
    lines: list[str] = [_heading("  ▸ AUDIT KEAMANAN WI-FI (DEFENSIF)", theme, width, theme.red)]
    target = info.ssid or "(SSID tidak diketahui)"
    if demo:
        target += "  [DEMO]"
    lines.extend(
        _paragraph(
            f"Target: {target}",
            theme,
            width,
            theme.white,
            prefix="  ",
            prefix_style=theme.dim,
        )
    )
    gauge = signal_bar(report.score, 10)
    score_plain = fit_text(f"  SKOR    : {report.score}/100  ({report.grade})  {gauge}", width)
    lines.append(_score_color(theme, report.score)(score_plain))
    if report.provisional:
        lines.extend(
            _paragraph(
                "Skor sementara: data keamanan belum lengkap. Jalankan scan dengan izin Lokasi aktif untuk hasil lebih akurat.",
                theme,
                width,
                theme.yellow,
                prefix="  * ",
                next_prefix="    ",
            )
        )
    lines.append("")

    for finding in report.findings:
        badge = _badge(finding.level, theme)
        title_plain = fit_text(finding.title, max(8, width - 9))
        lines.append("  " + badge + " " + theme.white(title_plain))
        lines.extend(
            _paragraph(
                finding.detail,
                theme,
                width,
                theme.gray,
                prefix="         ",
                next_prefix="         ",
                prefix_style=lambda text: text,
            )
        )

    lines.append("")
    lines.extend(
        _paragraph(
            "Skor ini indikatif dan hanya memeriksa kebersihan jaringan secara defensif, bukan uji penetrasi.",
            theme,
            width,
            theme.dim,
            prefix="  ",
        )
    )
    return "\n".join(fit_text(line, width) for line in lines)


# ---------------------------------------------------------------------------
# Ping
# ---------------------------------------------------------------------------


def _avg_style(theme: Theme, avg: Optional[float]) -> Callable[[object], str]:
    if avg is None:
        return theme.dim
    if avg <= 50:
        return theme.green
    if avg <= 150:
        return theme.yellow
    return theme.red


def render_ping(
    results: list[PingResult],
    theme: Theme,
    width: int = 80,
    demo: bool = False,
) -> str:
    width = _width(width)
    lines: list[str] = [_heading("  ▸ TES PING & LATENSI", theme, width, theme.red)]
    subtitle = "  3 paket per target  |  fallback TCP bila ICMP tidak tersedia"
    if demo:
        subtitle += "  |  MODE DEMO"
    lines.extend(_paragraph(subtitle, theme, width, theme.dim, prefix="  ", prefix_style=lambda text: text))
    lines.append("")

    if not results:
        lines.extend(_paragraph("Tidak ada target untuk diuji.", theme, width, theme.yellow, prefix="  "))
        return "\n".join(lines)

    if width >= 74:
        dest_w = max(14, width - 2 - (2 + 6) - (2 + 7) - (2 + 7) - (2 + 7) - (2 + 6))
        header = "  " + "  ".join(
            [
                "TARGET".ljust(dest_w),
                "METODE".ljust(6),
                "MIN".rjust(7),
                "AVG".rjust(7),
                "MAX".rjust(7),
                "LOSS".rjust(6),
            ]
        )
        lines.append(theme.dim(fit_text(header, width)))
        lines.append("  " + theme.dim("─" * (width - 2)))
        for item in results:
            dest = fit_text(f"{item.label} ({item.target})", dest_w)
            method = fit_text(item.method or "-", 6)
            if item.success:
                min_s = f"{item.min_ms:.1f}" if item.min_ms is not None else "-"
                avg_s = f"{item.avg_ms:.1f}" if item.avg_ms is not None else "-"
                max_s = f"{item.max_ms:.1f}" if item.max_ms is not None else "-"
                avg_col = pad_text(_avg_style(theme, item.avg_ms)(avg_s), 7, "right")
                loss_col = pad_text(theme.gray(f"{item.loss_percent:.1f}%"), 6, "right")
                row = "  " + "  ".join(
                    [
                        pad_text(theme.white(dest), dest_w),
                        pad_text(theme.dim(method), 6),
                        pad_text(theme.gray(min_s), 7, "right"),
                        avg_col,
                        pad_text(theme.gray(max_s), 7, "right"),
                        loss_col,
                    ]
                )
            else:
                row = "  " + "  ".join(
                    [
                        pad_text(theme.red(dest), dest_w),
                        pad_text(theme.dim(method or "-"), 6),
                        pad_text(theme.dim("-"), 7, "right"),
                        pad_text(theme.dim("-"), 7, "right"),
                        pad_text(theme.dim("-"), 7, "right"),
                        pad_text(theme.red(f"{item.loss_percent:.1f}%"), 6, "right"),
                    ]
                )
            lines.append(fit_text(row.rstrip(), width))
        failed = [item for item in results if not item.success]
        if failed:
            lines.append("")
            for item in failed:
                lines.extend(
                    _paragraph(
                        f"{item.label} ({item.target}): {item.error or 'tidak ada respons'}",
                        theme,
                        width,
                        theme.red,
                        prefix="  [!] ",
                        next_prefix="      ",
                        prefix_style=theme.red,
                    )
                )
    else:
        for index, item in enumerate(results, start=1):
            title = f"  [{index}] {item.label} — {item.target} ({item.method or '-'})"
            lines.append(theme.white(fit_text(title, width)))
            if item.success:
                avg_s = f"{item.avg_ms:.1f}" if item.avg_ms is not None else "-"
                detail = theme.dim("      avg ") + _avg_style(theme, item.avg_ms)(f"{avg_s} ms") + theme.dim(f"  |  loss {item.loss_percent:.1f}%")
                lines.append(fit_text(detail, width))
            else:
                lines.append(theme.red(fit_text("      [!] tidak ada respons  |  loss 100.0%", width)))
        lines.append(theme.dim(fit_text("  Tabel lengkap min/avg/max tampil pada layar lebar (>= 74 kolom).", width)))

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Public IP
# ---------------------------------------------------------------------------


def render_public_ip(
    data: Optional[PublicIP],
    error: str,
    theme: Theme,
    width: int = 80,
    demo: bool = False,
) -> str:
    width = _width(width)
    lines: list[str] = [_heading("  ▸ CEK IP PUBLIK", theme, width, theme.red)]
    lines.extend(
        _paragraph(
            "Sumber: ipinfo.io (permintaan HTTPS keluar hanya saat menu ini dipilih).",
            theme,
            width,
            theme.dim,
            prefix="  ",
            prefix_style=lambda text: text,
        )
    )
    lines.append("")
    if demo and data is not None:
        lines.append(theme.red("  [DEMO] Alamat dan lokasi di bawah ini adalah data simulasi."))
        lines.append("")
    if error or data is None:
        lines.extend(_paragraph("Gagal mengambil IP publik.", theme, width, theme.red, prefix="  [!] ", prefix_style=theme.red))
        lines.extend(_paragraph(error or "Tidak ada data.", theme, width, theme.gray, prefix="      ", next_prefix="      ", prefix_style=lambda text: text))
        lines.extend(
            _paragraph(
                "Periksa koneksi internet lalu coba lagi. Tool tetap bisa dipakai offline untuk info Wi-Fi lokal.",
                theme,
                width,
                theme.yellow,
                prefix="  ",
            )
        )
        return "\n".join(fit_text(line, width) for line in lines)

    lines.extend(_wrapped_field("IP PUBLIK", data.ip or "-", theme, width, theme.bright))
    lines.extend(_wrapped_field("HOSTNAME", data.hostname or "-", theme, width, theme.white))
    lines.extend(_wrapped_field("KOTA", data.city or "-", theme, width, theme.white))
    lines.extend(_wrapped_field("REGION", data.region or "-", theme, width, theme.white))
    lines.extend(_wrapped_field("NEGARA", data.country or "-", theme, width, theme.white))
    lines.extend(_wrapped_field("ISP / ORG", data.org or "-", theme, width, theme.white))
    lines.extend(_wrapped_field("TIMEZONE", data.timezone or "-", theme, width, theme.white))
    return "\n".join(fit_text(line, width) for line in lines)


# ---------------------------------------------------------------------------
# Help / monitor
# ---------------------------------------------------------------------------


def render_help(theme: Theme, width: int = 80) -> str:
    width = _width(width)
    lines: list[str] = [_heading("  ▸ BANTUAN TERMUX, IZIN & BATAS AMAN", theme, width, theme.red)]

    def heading(text: str) -> None:
        lines.append("")
        lines.extend(_paragraph(text, theme, width, theme.bright, prefix="  ▸ ", prefix_style=theme.green))

    def body(text: str, style: Optional[Callable[[object], str]] = None) -> None:
        lines.extend(_paragraph(text, theme, width, style or theme.gray, prefix="    "))

    heading("Termux yang disarankan")
    body("Pasang Termux dari F-Droid atau GitHub (versi Play Store sudah usang). Lalu jalankan: pkg update && pkg install python git")
    body("Clone repo GitHub, masuk foldernya, jalankan bash install.sh, lalu ketik killer-wifi.")

    heading("Agar SSID, BSSID, RSSI, dan scan terbaca")
    body("1. Pasang aplikasi Termux:API dari F-Droid (versinya harus cocok dengan Termux).")
    body("2. Jalankan: pkg install termux-api")
    body("3. Beri izin Lokasi untuk Termux DAN Termux:API di Setelan Android → Aplikasi → Izin.")
    body("4. Aktifkan Location/GPS, lalu uji: termux-wifi-connectioninfo dan termux-wifi-scaninfo")
    body("Android 10+ membatasi SSID dan scan tanpa izin Lokasi. Ini aturan sistem, bukan bug tool.")

    heading("Jika perintah ip tidak ditemukan")
    body("Jalankan: pkg install iproute2")

    heading("Tanpa Termux:API tetap bisa?")
    body("Bisa untuk IP lokal, gateway, interface, ping, IP publik, dan audit dasar. SSID, RSSI, serta scan jaringan sekitar butuh Termux:API.")

    heading("Batas aman")
    body("Boot screen (mounting /dev/sda1, bypassing firewall, decrypting keys) hanya animasi fiktif. Tool ini cuma diagnostik dan audit defensif: tidak ada deauth, jammer, cracking, packet injection, atau bypass firewall. Gunakan hanya di jaringan milikmu atau yang diizinkan.")

    heading("Perintah cepat")
    body("python3 killer_wifi.py --demo --fast    # pratinjau dengan data simulasi")
    body("python3 killer_wifi.py --skip-boot     # langsung ke dashboard")
    body("python3 killer_wifi.py --info          # laporan koneksi lalu keluar")
    body("python3 killer_wifi.py --json          # keluaran JSON untuk skrip")
    body("python3 killer_wifi.py --no-color      # tanpa warna ANSI")

    return "\n".join(fit_text(line, width) for line in lines)


def render_monitor_line(rssi: Optional[int], percent: Optional[int], theme: Theme, demo: bool = False) -> str:
    if percent is None:
        return theme.yellow("  Menunggu data RSSI... (q = berhenti)")
    bar = signal_bar(percent, 8)
    rssi_plain = f"{rssi:>4d} dBm" if rssi is not None else "   ? dBm"
    painter = signal_color(theme, percent)
    line = (
        theme.dim("  RSSI ")
        + theme.white(rssi_plain)
        + "  "
        + painter(f"{bar} {percent:3d}%")
        + (theme.red("  DEMO") if demo else "")
        + theme.dim("  (q=stop)")
    )
    return line


def render_monitor_header(info: WifiInfo, theme: Theme, width: int = 80, demo: bool = False) -> str:
    width = _width(width)
    lines: list[str] = [_heading("  ▸ MONITOR SINYAL REAL-TIME", theme, width, theme.red)]
    ssid = info.ssid or "(SSID tidak diketahui)"
    lines.extend(
        _paragraph(
            f"Target: {ssid}  |  interface: {info.interface or '-'}" + ("  |  MODE DEMO" if demo else ""),
            theme,
            width,
            theme.white,
            prefix="  ",
            prefix_style=theme.dim,
        )
    )
    lines.append(theme.dim("  Tekan q untuk berhenti. Di perangkat nyata, data diperbarui tiap ~1 detik."))
    lines.append("")
    return "\n".join(fit_text(line, width) for line in lines)


__all__ = [
    "format_link",
    "render_audit",
    "render_dashboard",
    "render_help",
    "render_info",
    "render_monitor_header",
    "render_monitor_line",
    "render_ping",
    "render_public_ip",
    "render_scan_result",
]

"""Wi-Fi detection and scanning for Termux (Android) and Linux."""

from __future__ import annotations

import re
from typing import Optional

from .models import (
    Network,
    ScanResult,
    WifiInfo,
    rssi_to_percent,
)
from .parsers import (
    WifiDataError,
    apply_termux_connectioninfo,
    clean_ssid,
    first_nonempty_line,
    parse_default_route,
    parse_ifconfig,
    parse_ip_addr,
    parse_iw_link,
    parse_nmcli_active,
    parse_nmcli_scan,
    parse_proc_route,
    parse_proc_wireless,
    parse_route_hint,
    parse_termux_connectioninfo,
    parse_termux_scaninfo,
    valid_rssi,
    looks_cellular,
    looks_wireless,
)
from .system import CommandResult, System

TERMUX_ADVICE = (
    "Di Termux: pasang aplikasi Termux:API (F-Droid), jalankan `pkg install termux-api`, "
    "lalu beri izin Lokasi untuk Termux dan Termux:API."
)
SCAN_ADVICE = (
    "Pemindai tidak tersedia. " + TERMUX_ADVICE + " Di Linux: gunakan NetworkManager (nmcli)."
)


def _add_source(sources: list[str], name: str) -> None:
    if name not in sources:
        sources.append(name)


def _add_note(notes: list[str], note: str) -> None:
    if note and note not in notes:
        notes.append(note)


def _error_detail(result: CommandResult) -> str:
    detail = first_nonempty_line(result.stderr) or first_nonempty_line(result.stdout)
    if not detail:
        return f"kode keluar {result.returncode}"
    return detail


def _detect_termux_connection(
    system: System,
    info: WifiInfo,
    sources: list[str],
    notes: list[str],
) -> None:
    command = system.path("termux-wifi-connectioninfo")
    if not command:
        return
    result = system.run([command], timeout=8.0)
    if result.returncode != 0:
        _add_note(
            notes,
            f"termux-wifi-connectioninfo gagal: {_error_detail(result)}. "
            "Pastikan aplikasi Termux:API terpasang dan izin Lokasi aktif.",
        )
        return
    try:
        data = parse_termux_connectioninfo(result.stdout)
    except WifiDataError as exc:
        _add_note(
            notes,
            f"Termux:API: {exc}. Pastikan aplikasi Termux:API terpasang dan izin Lokasi aktif.",
        )
        return
    if apply_termux_connectioninfo(data, info):
        _add_source(sources, "termux-api")


def _detect_from_ip(system: System, info: WifiInfo, sources: list[str]) -> None:
    ip_cmd = system.path("ip")
    if not ip_cmd:
        return

    route_outputs: list[str] = []
    default_gateway: Optional[str] = None
    default_iface: Optional[str] = None
    for args in (
        ["route", "show", "default"],
        ["route", "show", "table", "all"],
        ["route"],
    ):
        result = system.run([ip_cmd, *args], timeout=4.0)
        if result.returncode != 0 or not result.stdout.strip():
            continue
        route_outputs.append(result.stdout)
        gateway, iface = parse_default_route(result.stdout)
        if gateway:
            if default_gateway is None or (iface and looks_wireless(iface)):
                default_gateway = gateway
                default_iface = iface
        elif iface and not default_iface:
            default_iface = iface
        if default_gateway and default_iface and looks_wireless(default_iface):
            break

    hint_iface, hint_ip = parse_route_hint("\n".join(route_outputs))

    route_iface = default_iface or hint_iface
    addr_output = ""
    for args in (["-4", "addr", "show"], ["addr", "show"]):
        result = system.run([ip_cmd, *args], timeout=4.0)
        if result.returncode == 0 and result.stdout.strip():
            addr_output = result.stdout
            break
    addr_ip, addr_iface = parse_ip_addr(
        addr_output,
        preferred_iface=info.interface or route_iface,
    )

    used = False
    if default_gateway and not info.gateway:
        info.gateway = default_gateway
        used = True
    if route_iface and not info.interface:
        # If the API already gave us an IP, prefer the interface carrying that IP.
        if not (info.ip and addr_iface and addr_ip == info.ip and not looks_wireless(route_iface)):
            info.interface = route_iface
            used = True
    if addr_ip and not info.ip:
        info.ip = addr_ip
        used = True
    if addr_iface and not info.interface:
        info.interface = addr_iface
        used = True
    if hint_ip and not info.ip:
        info.ip = hint_ip
        used = True
    if used:
        _add_source(sources, "ip")


def _detect_proc_and_ifconfig(
    system: System,
    info: WifiInfo,
    sources: list[str],
) -> None:
    # Default gateway from /proc/net/route when `ip` is missing or incomplete.
    if not info.gateway or not info.interface:
        route_text = system.read_file("/proc/net/route")
        gateway, iface = parse_proc_route(route_text)
        used = False
        if gateway and not info.gateway:
            info.gateway = gateway
            used = True
        if iface and not info.interface:
            info.interface = iface
            used = True
        if used:
            _add_source(sources, "procfs")

    # ifconfig fallback for local IP / interface.
    if not info.ip or not info.interface:
        ifconfig_cmd = system.path("ifconfig")
        if ifconfig_cmd:
            result = system.run([ifconfig_cmd], timeout=4.0)
            if result.returncode == 0 and result.stdout.strip():
                mapping = parse_ifconfig(result.stdout)
                if mapping:
                    chosen: Optional[str] = None
                    if info.interface and info.interface in mapping:
                        chosen = info.interface
                    elif info.ip:
                        for iface, ip in mapping.items():
                            if ip == info.ip:
                                chosen = iface
                                break
                    if chosen is None:
                        chosen = next(
                            (iface for iface in mapping if looks_wireless(iface)),
                            next(iter(mapping)),
                        )
                    used = False
                    if not info.ip and mapping[chosen]:
                        info.ip = mapping[chosen]
                        used = True
                    if not info.interface and chosen:
                        info.interface = chosen
                        used = True
                    if used:
                        _add_source(sources, "ifconfig")

    # Signal strength from /proc/net/wireless (Linux).
    if info.rssi is None or info.signal_percent is None or not info.interface:
        stats = parse_proc_wireless(system.read_file("/proc/net/wireless"))
        if stats:
            iface = info.interface if info.interface in stats else None
            if iface is None:
                iface = next((name for name in stats if looks_wireless(name)), next(iter(stats)))
            if iface:
                used = False
                if not info.interface:
                    info.interface = iface
                    used = True
                entry = stats[iface]
                if info.rssi is None and entry.get("rssi") is not None:
                    info.rssi = entry["rssi"]
                    used = True
                if info.signal_percent is None and entry.get("signal_percent") is not None:
                    info.signal_percent = entry["signal_percent"]
                    used = True
                if used:
                    _add_source(sources, "procfs")


def _detect_linux_wireless_tools(
    system: System,
    info: WifiInfo,
    sources: list[str],
) -> None:
    if not info.ssid:
        iwgetid = system.path("iwgetid")
        if iwgetid:
            result = system.run([iwgetid, "-r"], timeout=4.0)
            if result.returncode == 0 and result.stdout.strip():
                ssid = clean_ssid(result.stdout.splitlines()[0])
                if ssid:
                    info.ssid = ssid
                    _add_source(sources, "iwgetid")

    iw = system.path("iw")
    if iw and (not info.ssid or info.rssi is None or not info.link_speed_mbps):
        iface = info.interface
        if not iface:
            result = system.run([iw, "dev"], timeout=4.0)
            if result.returncode == 0:
                match = re.search(r"Interface\s+(\S+)", result.stdout)
                if match:
                    iface = match.group(1)
        if iface:
            result = system.run([iw, "dev", iface, "link"], timeout=4.0)
            if result.returncode == 0 and result.stdout.strip():
                parsed = parse_iw_link(result.stdout)
                used = False
                if parsed.get("ssid") and not info.ssid:
                    info.ssid = parsed["ssid"]
                    used = True
                if parsed.get("bssid") and not info.bssid:
                    info.bssid = parsed["bssid"]
                    used = True
                if parsed.get("rssi") is not None and info.rssi is None:
                    info.rssi = parsed["rssi"]
                    info.signal_percent = rssi_to_percent(info.rssi)
                    used = True
                if parsed.get("link_speed_mbps") and not info.link_speed_mbps:
                    info.link_speed_mbps = parsed["link_speed_mbps"]
                    used = True
                if parsed.get("frequency_mhz") and not info.frequency_mhz:
                    info.frequency_mhz = parsed["frequency_mhz"]
                    used = True
                if iface and not info.interface:
                    info.interface = iface
                    used = True
                if used:
                    _add_source(sources, "iw")

    nmcli = system.path("nmcli")
    if nmcli and (not info.ssid or info.signal_percent is None or not info.security):
        result = system.run(
            [nmcli, "-t", "-f", "ACTIVE,SSID,SIGNAL,SECURITY", "dev", "wifi"],
            timeout=6.0,
        )
        if result.returncode == 0:
            active = parse_nmcli_active(result.stdout)
            if active:
                used = False
                if active.get("ssid") and not info.ssid:
                    info.ssid = active["ssid"]
                    used = True
                if active.get("signal_percent") is not None and info.signal_percent is None:
                    info.signal_percent = active["signal_percent"]
                    used = True
                if active.get("security") and not info.security:
                    info.security = active["security"]
                    used = True
                if used:
                    _add_source(sources, "nmcli")


def detect_wifi(system: Optional[System] = None) -> WifiInfo:
    """Detect the currently connected Wi-Fi / network and return WifiInfo."""
    system = system or System()
    info = WifiInfo()
    sources: list[str] = []
    notes: list[str] = []

    _detect_termux_connection(system, info, sources, notes)
    _detect_from_ip(system, info, sources)
    _detect_proc_and_ifconfig(system, info, sources)
    _detect_linux_wireless_tools(system, info, sources)

    if info.rssi is not None:
        info.rssi = valid_rssi(info.rssi)
        if info.rssi is not None and info.signal_percent is None:
            info.signal_percent = rssi_to_percent(info.rssi)

    info.ssid = clean_ssid(info.ssid)
    info.bssid = (info.bssid or "").strip()
    if info.ssid:
        info.connected = True
    elif info.interface and looks_cellular(info.interface):
        # Mobile data is reachable, but it is not the Wi-Fi target this tool reports on.
        info.connected = False
    else:
        info.connected = bool(info.ip)

    if not info.connected:
        if info.interface and looks_cellular(info.interface):
            _add_note(
                notes,
                f"Koneksi lewat {info.interface} adalah data seluler, bukan Wi-Fi. "
                "Aktifkan Wi-Fi lalu muat ulang dashboard.",
            )
        else:
            _add_note(notes, "Tidak ada koneksi Wi-Fi terdeteksi. Aktifkan Wi-Fi, lalu muat ulang dashboard.")
    else:
        if not info.ssid:
            _add_note(
                notes,
                "SSID tidak terbaca. Pasang aplikasi Termux:API + izin Lokasi untuk hasil lengkap (menu 7).",
            )
        if info.ssid and not info.ip:
            _add_note(notes, "SSID terbaca, tetapi IP lokal tidak terdeteksi.")
        if info.ssid and not info.security:
            _add_note(notes, "Keamanan Wi-Fi belum dicek. Jalankan Scan (2) atau Audit (3).")

    info.source = ", ".join(sources)
    info.notes = notes
    return info


def match_network(networks: list[Network], info: WifiInfo) -> Optional[Network]:
    """Find the scan entry that corresponds to the currently connected network."""
    if not networks:
        return None
    if info.bssid:
        target_bssid = info.bssid.lower()
        for net in networks:
            if net.bssid and net.bssid.lower() == target_bssid:
                return net
    ssid = clean_ssid(info.ssid)
    if ssid:
        candidates = [net for net in networks if net.ssid == ssid]
        if candidates:
            return max(
                candidates,
                key=lambda n: (
                    n.rssi if n.rssi is not None else -999,
                    n.signal_percent if n.signal_percent is not None else -1,
                ),
            )
    return None


def scan_networks(
    system: Optional[System] = None,
    interface: str = "",
    timeout: float = 12.0,
) -> ScanResult:
    """Scan nearby networks via Termux:API or NetworkManager (nmcli)."""
    del interface  # reserved for future platform-specific scanners
    system = system or System()
    errors: list[str] = []
    empty_success: Optional[str] = None

    termux_cmd = system.path("termux-wifi-scaninfo")
    if termux_cmd:
        result = system.run([termux_cmd], timeout=timeout)
        if result.returncode == 0:
            try:
                networks = parse_termux_scaninfo(result.stdout)
                if networks:
                    return ScanResult(networks=networks, error="", source="termux-api")
                empty_success = "termux-api"
            except WifiDataError as exc:
                errors.append(f"Termux:API: {exc}")
        else:
            errors.append(f"termux-wifi-scaninfo: {_error_detail(result)}")

    nmcli_cmd = system.path("nmcli")
    if nmcli_cmd:
        result = system.run(
            [
                nmcli_cmd,
                "-t",
                "-f",
                "IN-USE,SSID,BSSID,SIGNAL,SECURITY,CHAN,FREQ",
                "dev",
                "wifi",
                "list",
                "--rescan",
                "yes",
            ],
            timeout=max(8.0, timeout),
        )
        if result.returncode == 0:
            networks = parse_nmcli_scan(result.stdout)
            if networks:
                return ScanResult(networks=networks, error="", source="nmcli")
            empty_success = empty_success or "nmcli"
        else:
            errors.append(f"nmcli: {_error_detail(result)}")

    if empty_success:
        return ScanResult(networks=[], error="", source=empty_success)

    if errors:
        detail = " | ".join(errors)
        if system.is_termux():
            advice = TERMUX_ADVICE
        else:
            advice = SCAN_ADVICE
        return ScanResult(networks=[], error=f"{detail}. {advice}", source="")
    return ScanResult(networks=[], error=SCAN_ADVICE, source="")

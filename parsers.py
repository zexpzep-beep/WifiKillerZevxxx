"""Pure parsers and normalizers for Wi-Fi command output.

Everything in this module is side-effect free so it can be unit tested
without a real Wi-Fi adapter, Termux:API, or NetworkManager.
"""

from __future__ import annotations

import ipaddress
import json
import re
from typing import Any, Optional

from .models import (
    UNKNOWN_SECURITY,
    Network,
    WifiInfo,
    clamp_percent,
    rssi_to_percent,
)

IPV4_RE = re.compile(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$")
INVALID_SSIDS = {"", "<unknown ssid>", "unknown ssid", "<unknown>", "unknown", "0x"}


class WifiDataError(ValueError):
    """Raised when a Wi-Fi command returns an error or unusable payload."""


# ---------------------------------------------------------------------------
# Small normalization helpers
# ---------------------------------------------------------------------------


def is_ipv4(value: str) -> bool:
    try:
        ipaddress.IPv4Address(str(value))
        return True
    except (ipaddress.AddressValueError, ValueError):
        return False


def clean_ssid(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\x00", "").strip()
    if text.lower() in INVALID_SSIDS:
        return ""
    return text


def to_int(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    match = re.search(r"-?\d+(?:\.\d+)?", str(value))
    if not match:
        return None
    try:
        return int(float(match.group(0)))
    except ValueError:
        return None


def valid_rssi(value: Any) -> Optional[int]:
    number = to_int(value)
    if number is None:
        return None
    if number >= 0 or number < -120:
        return None
    return number


def first_nonempty_line(text: str, limit: int = 180) -> str:
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped:
            return stripped[:limit]
    return ""


def looks_wireless(iface: str) -> bool:
    name = (iface or "").lower()
    return (
        name.startswith("wlan")
        or name.startswith("wl")
        or "wifi" in name
        or name.startswith("swlan")
        or name.startswith("p2p")
        or name == "ap0"
    )


def looks_cellular(iface: str) -> bool:
    name = (iface or "").lower()
    return name.startswith(("rmnet", "ccmni", "pdp", "wwan", "seth", "clat"))


# ---------------------------------------------------------------------------
# Security classification
# ---------------------------------------------------------------------------


def detect_security(capabilities: Any) -> str:
    """Turn Termux/nmcli capability text into a friendly security label."""
    text = str(capabilities or "").upper()
    if not text.strip():
        return UNKNOWN_SECURITY

    has_wpa3 = "WPA3" in text or "SAE" in text
    has_wpa2 = "WPA2" in text
    has_wpa = bool(re.search(r"\bWPA\b", text)) or "WPA-" in text or "WPA1" in text

    parts: list[str] = []
    if has_wpa:
        parts.append("WPA")
    if has_wpa2:
        parts.append("WPA2")
    if has_wpa3:
        parts.append("WPA3")
    if parts:
        return "/".join(parts)

    if "WEP" in text:
        return "WEP"
    if any(marker in text for marker in ("ESS", "IBSS", "OPEN", "WPS")):
        return "TERBUKA"
    return UNKNOWN_SECURITY


def security_from_nmcli(value: Any) -> str:
    # Terse nmcli prints an empty field or "--" for open networks.
    text = str(value or "").strip()
    if text in ("", "--"):
        return "TERBUKA"
    return detect_security(text)


def is_unknown_security(security: str) -> bool:
    text = (security or "").strip().upper()
    return text in ("", UNKNOWN_SECURITY, "?", "UNKNOWN", "BELUM DICEK")


# ---------------------------------------------------------------------------
# JSON payloads (Termux:API)
# ---------------------------------------------------------------------------


def _decode_json_payload(text: str) -> Any:
    payload = (text or "").strip()
    if not payload:
        raise WifiDataError("output kosong")
    candidates = [payload]
    positions = sorted(
        (pos, opener, closer)
        for pos, opener, closer in (
            (payload.find("{"), "{", "}"),
            (payload.find("["), "[", "]"),
        )
        if pos != -1
    )
    for start, _opener, closer in positions:
        end = payload.rfind(closer)
        if end > start:
            snippet = payload[start : end + 1]
            if snippet not in candidates:
                candidates.append(snippet)
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    raise WifiDataError("respons bukan JSON yang valid")


def parse_termux_connectioninfo(text: str) -> dict[str, Any]:
    data = _decode_json_payload(text)
    if isinstance(data, dict) and data.get("error"):
        raise WifiDataError(str(data["error"]))
    if not isinstance(data, dict):
        raise WifiDataError("format connectioninfo tidak dikenali")
    return data


def apply_termux_connectioninfo(data: dict[str, Any], info: WifiInfo) -> bool:
    """Copy fields from a Termux connectioninfo payload into ``info``."""
    changed = False
    ssid = clean_ssid(data.get("ssid"))
    if ssid:
        info.ssid = ssid
        changed = True
    bssid = str(data.get("bssid") or "").strip()
    if bssid:
        info.bssid = bssid
        changed = True
    ip = str(data.get("ip") or "").strip()
    if is_ipv4(ip) and not ip.startswith("127."):
        info.ip = ip
        changed = True
    rssi = valid_rssi(data.get("rssi"))
    if rssi is not None:
        info.rssi = rssi
        info.signal_percent = rssi_to_percent(rssi)
        changed = True
    speed = None
    for key in (
        "linkSpeed",
        "linkSpeedMbps",
        "link_speed_mbps",
        "link_speed",
        "tx_link_speed",
        "rx_link_speed",
    ):
        speed = to_int(data.get(key))
        if speed is not None:
            break
    if speed is not None and speed > 0:
        info.link_speed_mbps = speed
        changed = True
    freq = to_int(data.get("frequency"))
    if freq is not None and freq > 0:
        info.frequency_mhz = freq
        changed = True
    return changed


def _strength(net: Network) -> tuple[int, int, int]:
    rssi = net.rssi if net.rssi is not None else -999
    percent = net.signal_percent if net.signal_percent is not None else -1
    return (rssi, percent, 1 if net.rssi is not None else 0)


def dedupe_networks(networks: list[Network]) -> list[Network]:
    best: dict[str, Network] = {}
    for net in networks:
        key = net.bssid.lower() if net.bssid else f"{net.ssid.lower()}|{net.frequency_mhz}"
        existing = best.get(key)
        if existing is None or _strength(net) > _strength(existing):
            best[key] = net
    return sorted(best.values(), key=lambda n: (_strength(n), n.ssid.lower()), reverse=True)


def parse_termux_scaninfo(text: str) -> list[Network]:
    data = _decode_json_payload(text)
    if isinstance(data, dict):
        if data.get("error"):
            raise WifiDataError(str(data["error"]))
        for key in ("results", "networks"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            raise WifiDataError("format scaninfo tidak dikenali")
    if not isinstance(data, list):
        raise WifiDataError("format scaninfo tidak dikenali")

    networks: list[Network] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        ssid = clean_ssid(item.get("ssid")) or "(tersembunyi)"
        bssid = str(item.get("bssid") or "").strip()
        rssi = valid_rssi(item.get("rssi"))
        freq = to_int(item.get("frequency"))
        caps = item.get("capabilities")
        if caps is None:
            caps = item.get("security")
        security = detect_security(caps)
        networks.append(
            Network(
                ssid=ssid,
                bssid=bssid,
                rssi=rssi,
                signal_percent=rssi_to_percent(rssi) if rssi is not None else None,
                security=security,
                frequency_mhz=freq if freq and freq > 0 else None,
            )
        )
    return dedupe_networks(networks)


# ---------------------------------------------------------------------------
# nmcli / iw
# ---------------------------------------------------------------------------


def split_nmcli_line(line: str) -> list[str]:
    """Split a terse nmcli line while honouring backslash-escaped colons."""
    fields: list[str] = []
    buffer: list[str] = []
    escaped = False
    for char in line.rstrip("\r\n"):
        if escaped:
            buffer.append(char)
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == ":":
            fields.append("".join(buffer))
            buffer = []
        else:
            buffer.append(char)
    if escaped:
        buffer.append("\\")
    fields.append("".join(buffer))
    return fields


def parse_nmcli_active(text: str) -> Optional[dict[str, Any]]:
    """Parse `nmcli -t -f ACTIVE,SSID,SIGNAL,SECURITY dev wifi`."""
    for line in (text or "").splitlines():
        if not line.strip():
            continue
        fields = split_nmcli_line(line)
        if len(fields) < 3:
            continue
        if fields[0].strip() not in ("yes", "*"):
            continue
        ssid = clean_ssid(fields[1])
        signal = clamp_percent(to_int(fields[2]))
        security = security_from_nmcli(fields[3]) if len(fields) > 3 else UNKNOWN_SECURITY
        return {"ssid": ssid, "signal_percent": signal, "security": security}
    return None


def parse_nmcli_scan(text: str) -> list[Network]:
    """Parse `nmcli -t -f IN-USE,SSID,BSSID,SIGNAL,SECURITY,CHAN,FREQ ...`."""
    networks: list[Network] = []
    for line in (text or "").splitlines():
        if not line.strip():
            continue
        fields = split_nmcli_line(line)
        if len(fields) < 5:
            continue
        raw_ssid = clean_ssid(fields[1])
        ssid = raw_ssid if raw_ssid and raw_ssid != "--" else "(tersembunyi)"
        bssid = fields[2].strip()
        signal = clamp_percent(to_int(fields[3]))
        security = security_from_nmcli(fields[4])
        channel = to_int(fields[5]) if len(fields) > 5 else None
        frequency = to_int(fields[6]) if len(fields) > 6 else None
        networks.append(
            Network(
                ssid=ssid,
                bssid=bssid,
                signal_percent=signal,
                security=security,
                channel=channel,
                frequency_mhz=frequency if frequency and frequency > 0 else None,
            )
        )
    return dedupe_networks(networks)


def parse_iw_link(text: str) -> dict[str, Any]:
    data: dict[str, Any] = {}
    raw = text or ""
    match = re.search(r"Connected to\s+([0-9A-Fa-f:]{17})", raw)
    if match:
        data["bssid"] = match.group(1)
    match = re.search(r"^\s*SSID:\s*(.*)$", raw, re.MULTILINE)
    if match:
        data["ssid"] = clean_ssid(match.group(1))
    match = re.search(r"^\s*signal:\s*(-?\d+(?:\.\d+)?)\s*dBm", raw, re.MULTILINE)
    if match:
        data["rssi"] = valid_rssi(int(float(match.group(1))))
    match = re.search(r"^\s*tx bitrate:\s*([\d.]+)\s*MBit/s", raw, re.MULTILINE)
    if match:
        data["link_speed_mbps"] = int(float(match.group(1)))
    match = re.search(r"^\s*freq:\s*(\d+)", raw, re.MULTILINE)
    if match:
        data["frequency_mhz"] = int(match.group(1))
    return data


# ---------------------------------------------------------------------------
# Routes, addresses, procfs
# ---------------------------------------------------------------------------


def parse_default_route(text: str) -> tuple[Optional[str], Optional[str]]:
    """Return (gateway, interface) from `ip route` output.

    When several routing tables are listed, prefer a wireless default route
    over cellular/other interfaces.
    """
    candidates: list[tuple[str, str]] = []
    interface_only: list[str] = []
    for line in (text or "").splitlines():
        match = re.search(
            r"^\s*(?:default|0\.0\.0\.0/0)\s+via\s+(\d{1,3}(?:\.\d{1,3}){3})\s+dev\s+(\S+)",
            line,
        )
        if match and is_ipv4(match.group(1)):
            candidates.append((match.group(1), match.group(2)))
            continue
        match = re.search(r"^\s*(?:default|0\.0\.0\.0/0)\s+dev\s+(\S+)", line)
        if match:
            interface_only.append(match.group(1))

    for gateway, iface in candidates:
        if looks_wireless(iface):
            return gateway, iface
    if candidates:
        return candidates[0]
    for iface in interface_only:
        if looks_wireless(iface):
            return None, iface
    if interface_only:
        return None, interface_only[0]
    return None, None


def parse_route_hint(text: str) -> tuple[Optional[str], Optional[str]]:
    """Extract an interface and optional `src` IP from arbitrary route lines.

    Prefers entries carrying a `src` address, then wireless interfaces.
    """
    entries: list[tuple[str, Optional[str]]] = []
    for line in (text or "").splitlines():
        dev_match = re.search(r"\bdev\s+(\S+)", line)
        if not dev_match:
            continue
        iface = dev_match.group(1)
        src_match = re.search(r"\bsrc\s+(\d{1,3}(?:\.\d{1,3}){3})", line)
        src: Optional[str] = None
        if src_match and is_ipv4(src_match.group(1)):
            src = src_match.group(1)
        entries.append((iface, src))

    for iface, src in entries:
        if src and looks_wireless(iface):
            return iface, src
    for iface, src in entries:
        if src:
            return iface, src
    for iface, _src in entries:
        if looks_wireless(iface):
            return iface, None
    if entries:
        return entries[0][0], None
    return None, None


def parse_ip_addr(text: str, preferred_iface: Optional[str] = None) -> tuple[str, str]:
    """Return (ip, interface) from `ip addr show` output."""
    mappings: dict[str, str] = {}
    current: Optional[str] = None
    for raw in (text or "").splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        header = re.match(r"^\d+:\s+([^:@\s]+)(?:@[^:\s]+)?:\s", line)
        if header:
            current = header.group(1)
        match = re.search(r"\binet\s+(?:addr:)?(\d{1,3}(?:\.\d{1,3}){3})(?:/\d+)?", line)
        if not match:
            continue
        ip = match.group(1)
        if not is_ipv4(ip) or ip.startswith("127."):
            continue
        owner = current
        tokens = line.split()
        if tokens:
            last = tokens[-1]
            skip_words = {"dynamic", "secondary", "primary", "global", "link", "brd", "valid_lft"}
            if last not in skip_words and re.match(r"^[A-Za-z][A-Za-z0-9_.-]*$", last):
                if owner is None or last == owner or looks_wireless(last) or last.startswith(
                    ("eth", "ccmni", "rmnet", "usb", "br", "tun", "wg", "ap")
                ):
                    owner = last
        if owner is None:
            owner = "?"
        mappings.setdefault(owner, ip)

    if not mappings:
        return "", ""
    if preferred_iface and preferred_iface in mappings:
        return mappings[preferred_iface], preferred_iface
    for iface, ip in mappings.items():
        if looks_wireless(iface):
            return ip, iface
    for iface, ip in mappings.items():
        if iface != "?":
            return ip, iface
    iface, ip = next(iter(mappings.items()))
    return ip, iface


def parse_ifconfig(text: str) -> dict[str, str]:
    mappings: dict[str, str] = {}
    current: Optional[str] = None
    for raw in (text or "").splitlines():
        if not raw.strip():
            continue
        line = raw.rstrip()
        if not line[0].isspace():
            first = line.split()[0].rstrip(":")
            if (
                first not in ("inet", "inet6", "RX", "TX", "collisions")
                and re.match(r"^[A-Za-z0-9_.-]+$", first)
                and ("flags=" in line or "Link encap" in line or line.startswith(first + " "))
            ):
                current = first
        match = re.search(r"\binet\s+(?:addr:)?(\d{1,3}(?:\.\d{1,3}){3})", line)
        if not match or current is None:
            continue
        ip = match.group(1)
        if is_ipv4(ip) and not ip.startswith("127.") and current not in mappings:
            mappings[current] = ip
    return mappings


def parse_proc_route(text: str) -> tuple[Optional[str], Optional[str]]:
    """Parse /proc/net/route -> (default gateway, interface)."""
    lines = (text or "").splitlines()
    candidates: list[tuple[str, str]] = []
    interface_only: list[str] = []
    for line in lines[1:]:
        parts = line.split()
        if len(parts) < 4:
            continue
        iface, destination, gateway_hex, _flags = parts[:4]
        if destination != "00000000":
            continue
        if iface not in interface_only:
            interface_only.append(iface)
        try:
            raw = int(gateway_hex, 16)
            gateway = str(ipaddress.IPv4Address(raw.to_bytes(4, "little")))
        except (ValueError, OverflowError):
            continue
        if gateway != "0.0.0.0":
            candidates.append((gateway, iface))
    for gateway, iface in candidates:
        if looks_wireless(iface):
            return gateway, iface
    if candidates:
        return candidates[0]
    for iface in interface_only:
        if looks_wireless(iface):
            return None, iface
    if interface_only:
        return None, interface_only[0]
    return None, None


def parse_proc_wireless(text: str) -> dict[str, dict[str, Optional[int]]]:
    """Parse /proc/net/wireless -> {iface: {rssi, signal_percent}}."""
    results: dict[str, dict[str, Optional[int]]] = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or ":" not in line:
            continue
        if line.startswith(("Inter-", "face", "|")):
            continue
        iface, rest = line.split(":", 1)
        iface = iface.strip()
        if not re.match(r"^[A-Za-z0-9_.-]+$", iface):
            continue
        tokens = rest.split()
        if len(tokens) < 3:
            continue
        try:
            quality = int(float(tokens[1]))
            rssi_value = int(float(tokens[2]))
        except ValueError:
            continue
        rssi = valid_rssi(rssi_value)
        if 0 <= quality <= 100:
            signal = clamp_percent(quality)
        else:
            signal = rssi_to_percent(rssi)
        results[iface] = {"rssi": rssi, "signal_percent": signal}
    return results


def parse_ping_times(text: str) -> list[float]:
    values: list[float] = []
    for raw in re.findall(r"time[=<]\s*([0-9]+(?:\.[0-9]+)?)\s*ms", text or "", re.IGNORECASE):
        try:
            values.append(float(raw))
        except ValueError:
            continue
    return values

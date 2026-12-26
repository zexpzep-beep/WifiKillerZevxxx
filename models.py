"""Data models shared across KILLER WIFI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

UNKNOWN_SECURITY = "TIDAK DIKETAHUI"


def rssi_to_percent(rssi: Optional[int]) -> Optional[int]:
    """Map a Wi-Fi RSSI value (dBm) to a 0-100 quality estimate."""
    if rssi is None:
        return None
    try:
        value = int(rssi)
    except (TypeError, ValueError):
        return None
    return max(0, min(100, int(2 * (value + 100))))


def clamp_percent(value: Optional[int]) -> Optional[int]:
    if value is None:
        return None
    try:
        return max(0, min(100, int(round(float(value)))))
    except (TypeError, ValueError):
        return None


@dataclass
class WifiInfo:
    connected: bool = False
    ssid: str = ""
    bssid: str = ""
    ip: str = ""
    gateway: str = ""
    interface: str = ""
    rssi: Optional[int] = None
    signal_percent: Optional[int] = None
    link_speed_mbps: Optional[int] = None
    frequency_mhz: Optional[int] = None
    security: str = ""
    source: str = ""
    notes: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.signal_percent is None and self.rssi is not None:
            self.signal_percent = rssi_to_percent(self.rssi)

    @property
    def ssid_display(self) -> str:
        return self.ssid or "(tidak diketahui)"

    def to_dict(self) -> dict[str, Any]:
        return {
            "connected": bool(self.connected),
            "ssid": self.ssid,
            "bssid": self.bssid,
            "ip": self.ip,
            "gateway": self.gateway,
            "interface": self.interface,
            "rssi": self.rssi,
            "signal_percent": self.signal_percent,
            "link_speed_mbps": self.link_speed_mbps,
            "frequency_mhz": self.frequency_mhz,
            "security": self.security,
            "source": self.source,
            "notes": list(self.notes),
        }


@dataclass
class Network:
    ssid: str
    bssid: str = ""
    rssi: Optional[int] = None
    signal_percent: Optional[int] = None
    security: str = UNKNOWN_SECURITY
    frequency_mhz: Optional[int] = None
    channel: Optional[int] = None

    def __post_init__(self) -> None:
        if self.signal_percent is None and self.rssi is not None:
            self.signal_percent = rssi_to_percent(self.rssi)
        if self.signal_percent is not None:
            self.signal_percent = clamp_percent(self.signal_percent)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ssid": self.ssid,
            "bssid": self.bssid,
            "rssi": self.rssi,
            "signal_percent": self.signal_percent,
            "security": self.security,
            "frequency_mhz": self.frequency_mhz,
            "channel": self.channel,
        }


@dataclass
class ScanResult:
    networks: list[Network] = field(default_factory=list)
    error: str = ""
    source: str = ""

    @property
    def ok(self) -> bool:
        return not self.error


@dataclass
class PingResult:
    label: str
    target: str
    method: str = ""
    sent: int = 0
    received: int = 0
    loss_percent: float = 0.0
    min_ms: Optional[float] = None
    avg_ms: Optional[float] = None
    max_ms: Optional[float] = None
    error: str = ""

    @property
    def success(self) -> bool:
        return self.received > 0 and self.avg_ms is not None


@dataclass
class Finding:
    level: str  # OK, WARN, RISK, INFO
    title: str
    detail: str
    penalty: int = 0


@dataclass
class AuditReport:
    score: int
    grade: str
    findings: list[Finding] = field(default_factory=list)
    provisional: bool = False


@dataclass
class PublicIP:
    ip: str = ""
    city: str = ""
    region: str = ""
    country: str = ""
    org: str = ""
    timezone: str = ""
    hostname: str = ""

    def location_line(self) -> str:
        parts = [part for part in (self.city, self.region, self.country) if part]
        return ", ".join(parts)

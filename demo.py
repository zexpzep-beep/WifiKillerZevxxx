"""Simulation data for --demo, unit tests and UI previews.

Addresses use documentation ranges (RFC 5737) and clearly fake hostnames.
"""

from __future__ import annotations

from .models import Network, PingResult, PublicIP, WifiInfo

DEMO_NOTICE = "Mode demo: seluruh data adalah simulasi, bukan jaringan nyata."


def demo_wifi_info() -> WifiInfo:
    return WifiInfo(
        connected=True,
        ssid="fsociety_5G",
        bssid="DE:AD:BE:EF:13:37",
        ip="192.168.1.42",
        gateway="192.168.1.1",
        interface="wlan0",
        rssi=-57,
        link_speed_mbps=433,
        frequency_mhz=5180,
        security="WPA2/WPA3",
        source="demo",
        notes=[DEMO_NOTICE],
    )


def demo_networks() -> list[Network]:
    return [
        Network(
            ssid="fsociety_5G",
            bssid="DE:AD:BE:EF:13:37",
            rssi=-48,
            security="WPA2/WPA3",
            frequency_mhz=5180,
        ),
        Network(
            ssid="fsociety_Guest",
            bssid="AA:BB:CC:00:00:02",
            rssi=-58,
            security="WPA2",
            frequency_mhz=2437,
        ),
        Network(
            ssid="DarkArmy_2G",
            bssid="00:11:22:33:44:55",
            rssi=-66,
            security="WPA2",
            frequency_mhz=2462,
        ),
        Network(
            ssid="KopiKenangan_Free",
            bssid="66:77:88:99:AA:BB",
            rssi=-72,
            security="TERBUKA",
            frequency_mhz=2412,
        ),
        Network(
            ssid="TP-Link_5G",
            bssid="24:2F:D0:AA:BB:CC",
            rssi=-76,
            security="WPA2",
            frequency_mhz=5745,
        ),
        Network(
            ssid="NETGEAR_OLD",
            bssid="12:34:56:78:9A:BC",
            rssi=-81,
            security="WEP",
            frequency_mhz=2437,
        ),
        Network(
            ssid="(tersembunyi)",
            bssid="F0:E1:D2:C3:B4:A5",
            rssi=-86,
            security="WPA2",
            frequency_mhz=5180,
        ),
    ]


def demo_public_ip() -> PublicIP:
    return PublicIP(
        ip="203.0.113.42",
        hostname="demo.killer-wifi.invalid",
        city="Jakarta",
        region="DKI Jakarta",
        country="ID",
        org="AS64500 FSOCIETY Demo Network",
        timezone="Asia/Jakarta",
    )


def demo_ping_results() -> list[PingResult]:
    return [
        PingResult(
            label="Gateway",
            target="192.168.1.1",
            method="ICMP",
            sent=3,
            received=3,
            loss_percent=0.0,
            min_ms=0.9,
            avg_ms=1.2,
            max_ms=1.7,
        ),
        PingResult(
            label="Cloudflare DNS",
            target="1.1.1.1",
            method="ICMP",
            sent=3,
            received=3,
            loss_percent=0.0,
            min_ms=13.2,
            avg_ms=14.1,
            max_ms=15.6,
        ),
        PingResult(
            label="Google DNS",
            target="8.8.8.8",
            method="ICMP",
            sent=3,
            received=3,
            loss_percent=0.0,
            min_ms=18.4,
            avg_ms=19.2,
            max_ms=21.0,
        ),
    ]


DEMO_RSSI_SEQUENCE = [-57, -54, -60, -66, -58, -52, -63, -59]

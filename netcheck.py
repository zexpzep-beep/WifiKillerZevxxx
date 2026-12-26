"""Latency, public IP and defensive Wi-Fi security audit helpers."""

from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Optional

from .demo import demo_ping_results
from .models import (
    AuditReport,
    Finding,
    PingResult,
    PublicIP,
    ScanResult,
    WifiInfo,
)
from .parsers import is_unknown_security, parse_ping_times
from .system import System
from .wifi import match_network

IPINFO_URL = "https://ipinfo.io/json"


# ---------------------------------------------------------------------------
# Ping / latency
# ---------------------------------------------------------------------------


def summarize_times(
    label: str,
    target: str,
    method: str,
    times: list[float],
    sent: int,
) -> PingResult:
    if not times:
        return PingResult(
            label=label,
            target=target,
            method=method,
            sent=max(0, sent),
            received=0,
            loss_percent=100.0 if sent > 0 else 0.0,
            error="tidak ada respons",
        )
    received = len(times)
    loss = max(0.0, (sent - received) / sent * 100.0) if sent > 0 else 0.0
    return PingResult(
        label=label,
        target=target,
        method=method,
        sent=sent,
        received=received,
        loss_percent=round(loss, 1),
        min_ms=round(min(times), 1),
        avg_ms=round(sum(times) / len(times), 1),
        max_ms=round(max(times), 1),
    )


def tcp_probe(host: str, port: int, timeout: float = 1.5) -> Optional[float]:
    start = time.perf_counter()
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            pass
    except OSError:
        return None
    return (time.perf_counter() - start) * 1000.0


def tcp_probe_any(host: str, ports: tuple[int, ...], timeout: float = 1.5) -> Optional[float]:
    for port in ports:
        elapsed = tcp_probe(host, port, timeout=timeout)
        if elapsed is not None:
            return elapsed
    return None


def probe_host(
    system: System,
    host: str,
    ports: tuple[int, ...] = (80, 443, 53),
    timeout: float = 1.5,
) -> Optional[float]:
    """Reachability probe: one ICMP ping, then TCP fallback."""
    if not host:
        return None
    ping = system.path("ping")
    if ping:
        result = system.run([ping, "-c", "1", "-W", "1", host], timeout=3.0)
        times = parse_ping_times(result.stdout)
        if times:
            return times[0]
        if result.returncode == 0 and (
            "1 received" in result.stdout or "1 packets received" in result.stdout
        ):
            return 0.0
    return tcp_probe_any(host, ports, timeout=timeout)


def ping_host(
    system: System,
    label: str,
    host: str,
    ports: tuple[int, ...],
    count: int = 3,
    tcp_probe_fn: Callable[..., Optional[float]] = tcp_probe_any,
) -> PingResult:
    ping = system.path("ping")
    if ping:
        result = system.run(
            [ping, "-c", str(count), "-W", "2", host],
            timeout=count * 2.5 + 3.0,
        )
        times = parse_ping_times(result.stdout)
        if times:
            return summarize_times(label, host, "ICMP", times, count)

    times: list[float] = []
    for index in range(count):
        elapsed = tcp_probe_fn(host, ports, timeout=1.2)
        if elapsed is None:
            if index == 0:
                # Do not burn the full timeout three times on an unreachable host.
                break
            continue
        times.append(float(elapsed))
    summary = summarize_times(label, host, "TCP", times, count)
    if not times:
        summary.error = "tidak ada respons ICMP/TCP"
    return summary


def run_ping_suite(
    info: WifiInfo,
    system: Optional[System] = None,
    demo: bool = False,
    tcp_probe_fn: Callable[..., Optional[float]] = tcp_probe_any,
) -> list[PingResult]:
    if demo:
        return demo_ping_results()
    system = system or System()
    targets: list[tuple[str, str, tuple[int, ...]]] = []
    if info.gateway:
        targets.append(("Gateway", info.gateway, (80, 443, 53)))
    targets.extend(
        [
            ("Cloudflare DNS", "1.1.1.1", (53, 443)),
            ("Google DNS", "8.8.8.8", (53, 443)),
        ]
    )
    seen: set[str] = set()
    results: list[PingResult] = []
    for label, host, ports in targets:
        if host in seen:
            continue
        seen.add(host)
        results.append(ping_host(system, label, host, ports, count=3, tcp_probe_fn=tcp_probe_fn))
    return results


# ---------------------------------------------------------------------------
# Public IP
# ---------------------------------------------------------------------------


def fetch_public_ip(timeout: float = 8.0) -> tuple[Optional[PublicIP], str]:
    request = urllib.request.Request(
        IPINFO_URL,
        headers={"User-Agent": "killer-wifi/1.0", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(65536).decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        return None, f"Gagal menghubungi ipinfo.io: {reason}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None, "Respons ipinfo.io bukan JSON yang valid."
    if not isinstance(data, dict):
        return None, "Respons ipinfo.io tidak dikenali."
    ip = str(data.get("ip") or "").strip()
    if not ip:
        return None, "ipinfo.io tidak mengembalikan alamat IP publik."
    return (
        PublicIP(
            ip=ip,
            hostname=str(data.get("hostname") or ""),
            city=str(data.get("city") or ""),
            region=str(data.get("region") or ""),
            country=str(data.get("country") or ""),
            org=str(data.get("org") or ""),
            timezone=str(data.get("timezone") or ""),
        ),
        "",
    )


# ---------------------------------------------------------------------------
# Defensive audit
# ---------------------------------------------------------------------------


def _grade_for(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    if score >= 40:
        return "D"
    return "E"


def build_audit(
    security: str,
    signal_percent: Optional[int] = None,
    gateway_ok: Optional[bool] = None,
    dns_ok: Optional[bool] = None,
    rssi: Optional[int] = None,
) -> AuditReport:
    """Build a defensive, heuristic Wi-Fi hygiene report.

    The score is educational, not a penetration test or a guarantee of safety.
    """
    findings: list[Finding] = []
    penalty = 0
    provisional = False
    missing_security = False
    missing_signal = False

    sec = (security or "").strip().upper()
    if is_unknown_security(sec):
        provisional = True
        missing_security = True
        findings.append(
            Finding(
                "INFO",
                "Keamanan Wi-Fi belum terverifikasi",
                "Data enkripsi belum tersedia. Jalankan Scan (2) atau Audit ulang saat Termux:API + izin Lokasi aktif.",
                0,
            )
        )
    elif sec in ("WPA2", "WPA3", "WPA2/WPA3"):
        findings.append(
            Finding(
                "OK",
                f"Enkripsi {security} aktif",
                "WPA2/WPA3 adalah pilihan yang baik untuk jaringan rumah. Gunakan password panjang dan unik.",
                0,
            )
        )
    elif sec in ("WPA", "WPA/WPA2"):
        cost = 10 if sec == "WPA/WPA2" else 15
        penalty += cost
        findings.append(
            Finding(
                "WARN",
                f"Enkripsi {security} masih mengizinkan WPA lama",
                "Jika router mendukung, matikan WPA/TKIP dan pakai WPA2-AES atau WPA3-SAE saja.",
                cost,
            )
        )
    elif "WPA" in sec:
        penalty += 15
        findings.append(
            Finding(
                "WARN",
                f"Enkripsi {security} belum optimal",
                "Aktifkan WPA2-AES atau WPA3-SAE di pengaturan router bila tersedia.",
                15,
            )
        )
    elif "WEP" in sec:
        penalty += 35
        findings.append(
            Finding(
                "RISK",
                "Enkripsi WEP sudah tidak aman",
                "WEP tidak lagi melindungi jaringan. Ganti ke WPA2-AES atau WPA3-SAE di router.",
                35,
            )
        )
    elif "TERBUKA" in sec or sec in ("OPEN", "--"):
        penalty += 40
        findings.append(
            Finding(
                "RISK",
                "Jaringan terbuka tanpa enkripsi",
                "Hindari mengakses akun sensitif di jaringan terbuka. Untuk jaringan milik sendiri, aktifkan WPA2/WPA3.",
                40,
            )
        )
    else:
        provisional = True
        missing_security = True
        findings.append(
            Finding(
                "INFO",
                "Jenis enkripsi tidak dikenali",
                "Menjalankan Scan ulang dapat membantu mengenali keamanan jaringan.",
                0,
            )
        )

    if signal_percent is None:
        provisional = True
        missing_signal = True
        findings.append(
            Finding(
                "INFO",
                "Kekuatan sinyal belum terbaca",
                "RSSI membutuhkan Termux:API + izin Lokasi, atau file /proc/net/wireless di Linux.",
                0,
            )
        )
    elif signal_percent >= 70:
        detail = f"Sinyal {signal_percent}%" + (f" ({rssi} dBm)" if rssi is not None else "") + "."
        findings.append(Finding("OK", "Kualitas sinyal baik", detail + " Koneksi stabil untuk sebagian besar aktivitas.", 0))
    elif signal_percent >= 40:
        extra = 10
        penalty += extra
        detail = f"Sinyal {signal_percent}%" + (f" ({rssi} dBm)" if rssi is not None else "") + "."
        findings.append(
            Finding(
                "WARN",
                "Kualitas sinyal sedang",
                detail + " Dekatkan perangkat ke router atau kurangi penghalang bila koneksi sering putus.",
                extra,
            )
        )
    else:
        extra = 20
        penalty += extra
        detail = f"Sinyal {signal_percent}%" + (f" ({rssi} dBm)" if rssi is not None else "") + "."
        findings.append(
            Finding(
                "RISK",
                "Kualitas sinyal lemah",
                detail + " Pindah lebih dekat ke router atau pertimbangkan access point tambahan.",
                extra,
            )
        )

    if gateway_ok is None:
        findings.append(
            Finding(
                "INFO",
                "Gateway tidak diuji",
                "Gateway belum diketahui. Pastikan Wi-Fi terhubung agar pemeriksaan router bisa dilakukan.",
                0,
            )
        )
    elif gateway_ok:
        findings.append(
            Finding(
                "OK",
                "Gateway merespons",
                "Router/gateway lokal dapat dijangkau dari perangkat ini.",
                0,
            )
        )
    else:
        penalty += 25
        findings.append(
            Finding(
                "RISK",
                "Gateway tidak merespons",
                "Periksa koneksi ke router. Gateway yang tidak merespons bisa berarti jaringan sedang bermasalah.",
                25,
            )
        )

    if dns_ok is None:
        findings.append(Finding("INFO", "Resolusi DNS belum diuji", "Pemeriksaan DNS tidak dijalankan.", 0))
    elif dns_ok:
        findings.append(
            Finding(
                "OK",
                "Resolusi DNS berfungsi",
                "Nama domain contoh berhasil diterjemahkan ke alamat IP.",
                0,
            )
        )
    else:
        penalty += 10
        findings.append(
            Finding(
                "WARN",
                "Resolusi DNS gagal",
                "Periksa koneksi internet atau pengaturan DNS. Coba DNS publik tepercaya bila perlu.",
                10,
            )
        )

    score = max(0, min(100, 100 - penalty))
    # Never hand out a top grade while core security fields could not be read.
    if missing_security:
        score = min(score, 60)
    elif missing_signal:
        score = min(score, 85)
    return AuditReport(score=score, grade=_grade_for(score), findings=findings, provisional=provisional)


def dns_resolves(hostname: str = "example.com") -> bool:
    try:
        socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
        return True
    except OSError:
        return False


def run_audit(
    info: WifiInfo,
    scan_result: Optional[ScanResult] = None,
    system: Optional[System] = None,
    demo: bool = False,
    dns_check: Callable[[str], bool] = dns_resolves,
    host_probe: Optional[Callable[[System, str, tuple[int, ...]], Optional[float]]] = None,
) -> AuditReport:
    if demo:
        return build_audit(
            security="WPA2/WPA3",
            signal_percent=info.signal_percent if info.signal_percent is not None else 86,
            gateway_ok=True,
            dns_ok=True,
            rssi=info.rssi if info.rssi is not None else -57,
        )

    system = system or System()
    matched = match_network(scan_result.networks, info) if scan_result else None
    security = info.security or (matched.security if matched else "")
    signal_percent = info.signal_percent
    if signal_percent is None and matched is not None:
        signal_percent = matched.signal_percent
    rssi = info.rssi if info.rssi is not None else (matched.rssi if matched else None)

    gateway_ok: Optional[bool] = None
    if info.gateway:
        probe = host_probe or (lambda sys_, host, ports: probe_host(sys_, host, ports))
        gateway_ok = probe(system, info.gateway, (80, 443, 53)) is not None

    dns_ok: Optional[bool] = bool(dns_check("example.com"))
    return build_audit(
        security=security,
        signal_percent=signal_percent,
        gateway_ok=gateway_ok,
        dns_ok=dns_ok,
        rssi=rssi,
    )


__all__ = [
    "build_audit",
    "dns_resolves",
    "fetch_public_ip",
    "ping_host",
    "probe_host",
    "run_audit",
    "run_ping_suite",
    "summarize_times",
    "tcp_probe",
    "tcp_probe_any",
]

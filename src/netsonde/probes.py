"""Measurement probes: iperf3 bandwidth and traceroute path discovery.

All subprocess calls use ``CREATE_NO_WINDOW`` on Windows to avoid flashing a
console window when the app runs as a windowed (``--windowed``) exe.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

# Prevent a console window from flashing for each subprocess on Windows.
# On other platforms the flag does not exist, so fall back to 0.
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

IPERF_DEFAULT_PORT = 5201


def app_dir() -> Path:
    """Directory to treat as the application's home.

    When frozen by PyInstaller this is the folder that contains the ``.exe``
    (so a user can drop ``iperf3.exe`` next to it). During development it is the
    project root (two levels up from this file: ``src/netsonde``).
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def _console_encoding() -> str:
    """Best-effort console (OEM) code page for decoding native tool output.

    Windows console tools such as ``tracert`` emit text in the OEM code page
    (e.g. cp932 on Japanese Windows), not UTF-8. Decoding with the right code
    page keeps host names readable; numeric fields we parse are ASCII either
    way.
    """
    if sys.platform == "win32":
        try:
            import ctypes

            return f"cp{ctypes.windll.kernel32.GetOEMCP()}"  # type: ignore[attr-defined]
        except Exception:
            return "utf-8"
    return "utf-8"


def find_exe(name: str) -> str | None:
    """Locate an executable by *name* (without extension).

    Search order:

    1. Alongside the running application (``app_dir()``), trying ``.exe`` too.
    2. The system ``PATH`` (via :func:`shutil.which`).

    Returns the absolute path as a string, or ``None`` if not found.
    """
    candidates = [name]
    if sys.platform == "win32" and not name.lower().endswith(".exe"):
        candidates.append(f"{name}.exe")

    base = app_dir()
    for cand in candidates:
        local = base / cand
        if local.is_file():
            return str(local)

    for cand in candidates:
        found = shutil.which(cand)
        if found:
            return found

    return None


def run_iperf(
    server: str,
    port: int = IPERF_DEFAULT_PORT,
    duration: int = 10,
    reverse: bool = False,
    iperf_path: str | None = None,
) -> dict[str, Any]:
    """Run an iperf3 client test against *server* and parse the JSON result.

    Returns a dict with keys:

    - ``ok``: whether a throughput figure was obtained.
    - ``mbps``: primary throughput in Mbit/s (receiver side), or ``None``.
    - ``sent_mbps`` / ``recv_mbps``: per-direction figures when available.
    - ``error``: human-readable error string, or ``None``.
    - ``reverse``: echo of the requested direction.
    """
    exe = iperf_path or find_exe("iperf3")
    if not exe:
        return {
            "ok": False,
            "mbps": None,
            "sent_mbps": None,
            "recv_mbps": None,
            "reverse": reverse,
            "error": (
                "iperf3.exe が見つかりません。exe と同じフォルダに置くか、"
                "PATH を通してください。"
            ),
        }

    cmd = [exe, "-c", server, "-p", str(port), "-t", str(duration), "-J"]
    if reverse:
        cmd.append("-R")

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding=_console_encoding(),
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
            timeout=duration + 20,
            check=False,
        )
    except FileNotFoundError:
        return {
            "ok": False,
            "mbps": None,
            "sent_mbps": None,
            "recv_mbps": None,
            "reverse": reverse,
            "error": f"iperf3 を実行できませんでした: {exe}",
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "mbps": None,
            "sent_mbps": None,
            "recv_mbps": None,
            "reverse": reverse,
            "error": "iperf3 がタイムアウトしました。",
        }

    return _parse_iperf_json(proc.stdout, proc.stderr, reverse)


def _parse_iperf_json(stdout: str, stderr: str, reverse: bool) -> dict[str, Any]:
    try:
        data = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        msg = (stderr or "").strip() or (stdout or "").strip() or "iperf3 の出力を解析できませんでした。"
        return {
            "ok": False,
            "mbps": None,
            "sent_mbps": None,
            "recv_mbps": None,
            "reverse": reverse,
            "error": msg,
        }

    if data.get("error"):
        return {
            "ok": False,
            "mbps": None,
            "sent_mbps": None,
            "recv_mbps": None,
            "reverse": reverse,
            "error": str(data["error"]),
        }

    end = data.get("end", {})

    def _mbps(section: str) -> float | None:
        bps = end.get(section, {}).get("bits_per_second")
        return round(bps / 1_000_000, 2) if isinstance(bps, (int, float)) else None

    sent = _mbps("sum_sent")
    recv = _mbps("sum_received")
    primary = recv if recv is not None else sent

    return {
        "ok": primary is not None,
        "mbps": primary,
        "sent_mbps": sent,
        "recv_mbps": recv,
        "reverse": reverse,
        "error": None if primary is not None else "iperf3 から帯域値を取得できませんでした。",
    }


def _bps_to_mbps(section: dict[str, Any] | None) -> float | None:
    bps = (section or {}).get("bits_per_second")
    return round(bps / 1_000_000, 2) if isinstance(bps, (int, float)) else None


def _consume_iperf_stream(lines, reverse: bool, on_interval=None) -> dict[str, Any]:
    """Parse iperf3 ``--json-stream`` (line-delimited JSON) into a summary.

    Each ``interval`` event carries a per-second ``sum.bits_per_second`` — passed
    to *on_interval(mbps, elapsed_seconds)* for live UI updates. The ``end`` event
    carries the final ``sum_sent`` / ``sum_received``. ``error`` events (e.g.
    connection refused) set the error message.
    """
    error = None
    sent = recv = None
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            continue
        event = obj.get("event")
        data = obj.get("data") or {}
        if event == "interval":
            bps = (data.get("sum") or {}).get("bits_per_second")
            if isinstance(bps, (int, float)) and on_interval is not None:
                on_interval(round(bps / 1_000_000, 2), (data.get("sum") or {}).get("end"))
        elif event == "error":
            error = data if isinstance(data, str) else str(data)
        elif event == "end":
            sent = _bps_to_mbps(data.get("sum_sent"))
            recv = _bps_to_mbps(data.get("sum_received"))

    primary = recv if recv is not None else sent
    ok = primary is not None and error is None
    return {
        "ok": ok,
        "mbps": primary,
        "sent_mbps": sent,
        "recv_mbps": recv,
        "reverse": reverse,
        "error": error or (None if ok else "iperf3 から帯域値を取得できませんでした。"),
    }


def run_iperf_stream(
    server: str,
    port: int = IPERF_DEFAULT_PORT,
    duration: int = 10,
    reverse: bool = False,
    iperf_path: str | None = None,
    on_interval=None,
) -> dict[str, Any]:
    """Like :func:`run_iperf`, but streams per-second results via ``--json-stream``.

    *on_interval(mbps, elapsed_seconds)* is called for each 1-second interval so
    the GUI gauge can update live. Returns the same summary dict as ``run_iperf``.
    """
    exe = iperf_path or find_exe("iperf3")
    if not exe:
        return {
            "ok": False,
            "mbps": None,
            "sent_mbps": None,
            "recv_mbps": None,
            "reverse": reverse,
            "error": (
                "iperf3.exe が見つかりません。exe と同じフォルダに置くか、"
                "PATH を通してください。"
            ),
        }

    cmd = [exe, "-c", server, "-p", str(port), "-t", str(duration), "--json-stream"]
    if reverse:
        cmd.append("-R")

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding=_console_encoding(),
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
            bufsize=1,
        )
    except FileNotFoundError:
        return {
            "ok": False,
            "mbps": None,
            "sent_mbps": None,
            "recv_mbps": None,
            "reverse": reverse,
            "error": f"iperf3 を実行できませんでした: {exe}",
        }

    try:
        result = _consume_iperf_stream(proc.stdout, reverse, on_interval)
    finally:
        if proc.stdout:
            proc.stdout.close()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
    return result


_HOP_RE = re.compile(r"^\s*(\d+)\s+(.*\S)\s*$")
_MS_RE = re.compile(r"<?\s*(\d+)\s*ms", re.IGNORECASE)
_IPV4_RE = re.compile(r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})")


def run_traceroute(
    host: str,
    max_hops: int = 30,
    tracert_path: str | None = None,
) -> dict[str, Any]:
    """Trace the network path to *host* using Windows ``tracert``.

    Returns a dict with ``ok``, ``hops`` (a list of hop dicts) and ``error``.
    Each hop dict has ``hop``, ``host``, ``ip``, ``times_ms`` and ``timeout``.
    """
    exe = tracert_path or find_exe("tracert") or "tracert"

    # Resolve names (for readable hosts), bounded hops, short per-hop timeout
    # to keep the UI responsive.
    cmd = [exe, "-h", str(max_hops), "-w", "1000", host]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding=_console_encoding(),
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
            timeout=max_hops * 3 + 20,
            check=False,
        )
    except FileNotFoundError:
        return {"ok": False, "hops": [], "error": "tracert を実行できませんでした。"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "hops": [], "error": "traceroute がタイムアウトしました。"}

    hops = parse_traceroute(proc.stdout)
    if not hops:
        msg = (proc.stderr or "").strip() or (proc.stdout or "").strip() or "経路を取得できませんでした。"
        return {"ok": False, "hops": [], "error": msg}
    return {"ok": True, "hops": hops, "error": None}


def parse_traceroute(text: str) -> list[dict[str, Any]]:
    """Parse ``tracert`` stdout into a list of hop dicts."""
    hops: list[dict[str, Any]] = []
    for line in (text or "").splitlines():
        m = _HOP_RE.match(line)
        if not m:
            continue
        hop_num = int(m.group(1))
        rest = m.group(2)

        times = [int(v) for v in _MS_RE.findall(rest)]
        ip_match = _IPV4_RE.search(rest)
        ip = ip_match.group(1) if ip_match else None

        # Host name: text inside "name [ip]" or the bare token before the ip.
        host_name = None
        name_match = re.search(r"([A-Za-z0-9][A-Za-z0-9.\-]*)\s*\[", rest)
        if name_match:
            host_name = name_match.group(1)
        elif ip:
            host_name = ip

        timeout = ip is None and not times

        hops.append(
            {
                "hop": hop_num,
                "host": host_name or "*",
                "ip": ip,
                "times_ms": times,
                "timeout": timeout,
            }
        )
    return hops


# --------------------------------------------------------------------------- #
# ping (connectivity / latency — works against any reachable IP host)
# --------------------------------------------------------------------------- #
# Matches "time=5ms", "time<1ms", and the Japanese "時間 =5ms" / "時間 <1ms".
_PING_TIME_RE = re.compile(r"(?:time|時間)\s*([<=])\s*(\d+)\s*ms", re.IGNORECASE)
_PING_TTL_RE = re.compile(r"TTL\s*[=＝]\s*(\d+)", re.IGNORECASE)
_PING_DNS_FAIL = ("could not find host", "ホストが見つかりません", "名前が解決")


def parse_ping(text: str) -> dict[str, Any]:
    """Parse the output of a single Windows ``ping -n 1`` into one sample.

    A successful echo reply is the only case where Windows prints ``TTL=`` — we
    key the reply flag off that, which cleanly excludes "Destination host
    unreachable" / "Request timed out" lines (they carry no TTL).
    """
    t = text or ""
    ttl_m = _PING_TTL_RE.search(t)
    time_m = _PING_TIME_RE.search(t)
    reply = ttl_m is not None

    rtt: int | None = None
    if reply and time_m:
        rtt = 0 if time_m.group(1) == "<" else int(time_m.group(2))

    error = None
    if not reply and any(m in t.lower() or m in t for m in _PING_DNS_FAIL):
        error = "ホスト名を解決できませんでした。"

    return {
        "reply": reply,
        "rtt_ms": rtt,
        "ttl": int(ttl_m.group(1)) if ttl_m else None,
        "error": error,
    }


def run_ping_once(
    host: str,
    timeout_ms: int = 1000,
    ping_path: str | None = None,
) -> dict[str, Any]:
    """Send a single ICMP echo to *host* and return one parsed sample."""
    exe = ping_path or "ping"
    cmd = [exe, "-n", "1", "-w", str(timeout_ms), host]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding=_console_encoding(),
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
            timeout=timeout_ms / 1000 + 5,
            check=False,
        )
    except FileNotFoundError:
        return {"reply": False, "rtt_ms": None, "ttl": None, "error": "ping を実行できませんでした。"}
    except subprocess.TimeoutExpired:
        return {"reply": False, "rtt_ms": None, "ttl": None, "error": "ping がタイムアウトしました。"}
    return parse_ping(proc.stdout)


def run_ping_batch(
    host: str,
    count: int = 4,
    timeout_ms: int = 1000,
    ping_path: str | None = None,
) -> dict[str, Any]:
    """Ping *host* *count* times and return aggregated statistics."""
    count = max(1, count)
    sent = 0
    received = 0
    rtts: list[int] = []
    samples: list[int | None] = []
    for _ in range(count):
        s = run_ping_once(host, timeout_ms=timeout_ms, ping_path=ping_path)
        sent += 1
        if s["reply"]:
            received += 1
            rtt = 0 if s["rtt_ms"] is None else s["rtt_ms"]
            rtts.append(rtt)
            samples.append(rtt)
        else:
            samples.append(None)

    loss = round((sent - received) / sent * 100, 1) if sent else 0.0
    return {
        "host": host,
        "sent": sent,
        "received": received,
        "loss_pct": loss,
        "rtt_min": min(rtts) if rtts else None,
        "rtt_avg": round(sum(rtts) / len(rtts), 1) if rtts else None,
        "rtt_max": max(rtts) if rtts else None,
        "samples": samples,
        "alive": received > 0,
    }


def iperf_status(iperf_path: str | None = None) -> dict[str, Any]:
    """Report whether iperf3 is available, for startup UI checks."""
    exe = iperf_path or find_exe("iperf3")
    return {"found": exe is not None, "path": exe}

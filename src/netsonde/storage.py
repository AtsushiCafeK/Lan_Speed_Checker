"""Persistent storage for servers, results and settings.

Data lives under ``%APPDATA%\\NetSonde\\`` on Windows so the app keeps working
after being packaged into an exe placed in a read-only location such as
``Program Files``. A ``NETSONDE_DATA_DIR`` environment variable overrides the
location (used by the tests).
"""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

APP_NAME = "NetSonde"

SERVERS_FILE = "servers.json"
RESULTS_FILE = "results.csv"
PING_RESULTS_FILE = "ping_results.csv"
TRACE_RESULTS_FILE = "trace_results.csv"
SETTINGS_FILE = "settings.json"

DEFAULT_SETTINGS: dict[str, Any] = {"max_mbps": 1000, "skin": "amber"}

RESULT_FIELDS = [
    "timestamp",
    "name",
    "host",
    "port",
    "direction",
    "mbps",
    "hops",
    "error",
]

PING_FIELDS = [
    "timestamp",
    "name",
    "host",
    "sent",
    "received",
    "loss_pct",
    "rtt_min",
    "rtt_avg",
    "rtt_max",
    "hops",
    "note",
    "trace",  # JSON-encoded traceroute hops (optional)
]

TRACE_FIELDS = [
    "timestamp",
    "name",
    "host",
    "hops",
    "reached",
    "note",
    "trace",  # JSON-encoded traceroute hops
]


def data_dir() -> Path:
    """Return the writable data directory, creating it if needed."""
    override = os.environ.get("NETSONDE_DATA_DIR")
    if override:
        base = Path(override)
    else:
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) / APP_NAME if appdata else Path.home() / f".{APP_NAME.lower()}"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _path(filename: str) -> Path:
    return data_dir() / filename


# --------------------------------------------------------------------------- #
# Servers
# --------------------------------------------------------------------------- #
def load_servers() -> list[dict[str, Any]]:
    path = _path(SERVERS_FILE)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    if isinstance(data, list):
        return [s for s in data if isinstance(s, dict)]
    return []


def save_servers(servers: list[dict[str, Any]]) -> None:
    _path(SERVERS_FILE).write_text(
        json.dumps(servers, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def add_server(name: str, host: str, port: int = 5201) -> list[dict[str, Any]]:
    servers = load_servers()
    entry = {"name": name.strip() or host, "host": host.strip(), "port": int(port)}
    # Replace an existing entry with the same host:port instead of duplicating.
    servers = [s for s in servers if not (s.get("host") == entry["host"] and int(s.get("port", 0)) == entry["port"])]
    servers.append(entry)
    save_servers(servers)
    return servers


def parse_bulk_servers(text: str, default_port: int = 5201) -> list[dict[str, Any]]:
    """Parse multi-line ``IP[,メモ]`` (or ``IP<space>メモ``) text into entries.

    - Blank lines and lines starting with ``#`` are ignored.
    - A comma separates host and memo; otherwise the first whitespace does.
    - An optional ``host:port`` sets the port (useful for iperf3 targets).
    """
    entries: list[dict[str, Any]] = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue

        if "," in line:
            host, _, note = line.partition(",")
        else:
            parts = line.split(None, 1)
            host = parts[0]
            note = parts[1] if len(parts) > 1 else ""
        host = host.strip()
        note = note.strip()
        if not host:
            continue

        port = default_port
        if host.count(":") == 1:
            h, _, p = host.partition(":")
            if p.isdigit():
                host, port = h.strip(), int(p)

        entries.append({"name": note or host, "host": host, "port": port})
    return entries


def add_servers_bulk(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add/replace many servers at once (dedupe by host:port)."""
    servers = load_servers()
    for e in entries:
        host = e["host"]
        port = int(e.get("port", 5201))
        servers = [s for s in servers if not (s.get("host") == host and int(s.get("port", 0)) == port)]
        servers.append({"name": e.get("name") or host, "host": host, "port": port})
    save_servers(servers)
    return servers


def remove_server(host: str, port: int = 5201) -> list[dict[str, Any]]:
    servers = [
        s
        for s in load_servers()
        if not (s.get("host") == host and int(s.get("port", 0)) == int(port))
    ]
    save_servers(servers)
    return servers


# --------------------------------------------------------------------------- #
# Results history
# --------------------------------------------------------------------------- #
def append_result(
    name: str,
    host: str,
    port: int,
    direction: str,
    mbps: float | None,
    hops: int | None,
    error: str | None = None,
    timestamp: str | None = None,
) -> dict[str, Any]:
    row = {
        "timestamp": timestamp or datetime.now().isoformat(timespec="seconds"),
        "name": name,
        "host": host,
        "port": port,
        "direction": direction,
        "mbps": "" if mbps is None else mbps,
        "hops": "" if hops is None else hops,
        "error": error or "",
    }
    path = _path(RESULTS_FILE)
    new_file = not path.is_file()
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=RESULT_FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow(row)
    return row


def load_results() -> list[dict[str, Any]]:
    path = _path(RESULTS_FILE)
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


# --------------------------------------------------------------------------- #
# Ping session records (connectivity checks)
# --------------------------------------------------------------------------- #
def append_ping_result(
    name: str,
    host: str,
    sent: int,
    received: int,
    loss_pct: float,
    rtt_min: float | None,
    rtt_avg: float | None,
    rtt_max: float | None,
    hops: int | None,
    note: str = "",
    trace: list[dict[str, Any]] | None = None,
    timestamp: str | None = None,
) -> dict[str, Any]:
    row = {
        "timestamp": timestamp or datetime.now().isoformat(timespec="seconds"),
        "name": name,
        "host": host,
        "sent": sent,
        "received": received,
        "loss_pct": loss_pct,
        "rtt_min": "" if rtt_min is None else rtt_min,
        "rtt_avg": "" if rtt_avg is None else rtt_avg,
        "rtt_max": "" if rtt_max is None else rtt_max,
        "hops": "" if hops is None else hops,
        "note": note or "",
        "trace": json.dumps(trace, ensure_ascii=False) if trace else "",
    }
    path = _path(PING_RESULTS_FILE)
    new_file = not path.is_file()
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=PING_FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow(row)
    return row


def load_ping_results() -> list[dict[str, Any]]:
    path = _path(PING_RESULTS_FILE)
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


# --------------------------------------------------------------------------- #
# Traceroute session records
# --------------------------------------------------------------------------- #
def append_trace_result(
    name: str,
    host: str,
    hops: int | None,
    reached: bool,
    note: str = "",
    trace: list[dict[str, Any]] | None = None,
    timestamp: str | None = None,
) -> dict[str, Any]:
    row = {
        "timestamp": timestamp or datetime.now().isoformat(timespec="seconds"),
        "name": name,
        "host": host,
        "hops": "" if hops is None else hops,
        "reached": "yes" if reached else "no",
        "note": note or "",
        "trace": json.dumps(trace, ensure_ascii=False) if trace else "",
    }
    path = _path(TRACE_RESULTS_FILE)
    new_file = not path.is_file()
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=TRACE_FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow(row)
    return row


def load_trace_results() -> list[dict[str, Any]]:
    path = _path(TRACE_RESULTS_FILE)
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


# --------------------------------------------------------------------------- #
# Text export (human-readable reports)
# --------------------------------------------------------------------------- #
EXPORTS_DIR = "exports"


def export_dir() -> Path:
    """User-facing folder for exported .txt files.

    Uses ``Documents\\NetSonde\\exports`` — user-facing and reliably openable in
    Explorer (some machines refuse to open ``%APPDATA%`` subfolders in Explorer,
    and Documents is easier for users to find than the hidden AppData folder).
    App state (servers/results/settings) stays in :func:`data_dir`.
    ``NETSONDE_DATA_DIR`` still redirects everything (used by the tests).
    """
    override = os.environ.get("NETSONDE_DATA_DIR")
    if override:
        base = Path(override)
    else:
        docs = Path.home() / "Documents"
        base = (docs if docs.is_dir() else Path.home()) / APP_NAME
    d = base / EXPORTS_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def _val(row: dict[str, Any], key: str, default: str = "--") -> str:
    v = row.get(key)
    return default if v is None or v == "" else str(v)


def _hop_lines(trace_json: str, indent: str = "      ") -> list[str]:
    """Render a JSON-encoded traceroute hop list as aligned text lines."""
    try:
        hops = json.loads(trace_json) if trace_json else []
    except (json.JSONDecodeError, TypeError):
        return []
    lines = []
    for h in hops:
        times = (
            "* * *"
            if h.get("timeout")
            else ("  ".join(f"{t}ms" for t in h.get("times_ms") or []) or "*")
        )
        host_ip = h.get("host") or "*"
        if h.get("ip") and h.get("ip") != h.get("host"):
            host_ip = f"{host_ip} [{h['ip']}]"
        lines.append(f"{indent}{str(h.get('hop', '')):>2}  {host_ip:<28} {times}")
    return lines


def render_results_report() -> str:
    """Build a readable text report of the bandwidth-measurement history."""
    rows = load_results()
    lines = [
        "NetSonde — 帯域計測履歴 (results.csv)",
        f"エクスポート日時: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"件数: {len(rows)}",
        "=" * 60,
        "",
    ]
    if not rows:
        lines.append("(履歴なし)")
    for r in rows:
        ts = _val(r, "timestamp", "").replace("T", " ")
        lines.append(f"[{ts}] {r.get('name') or r.get('host')} ({_val(r, 'host', '')}:{_val(r, 'port', '')})")
        lines.append(f"    方向: {_val(r, 'direction', '-')}   帯域: {_val(r, 'mbps')} Mbps")
        if r.get("error"):
            lines.append(f"    エラー: {r['error']}")
        lines.append("")
    return "\n".join(lines)


def render_ping_report() -> str:
    """Build a readable text report of the ping / batch session records."""
    rows = load_ping_results()
    lines = [
        "NetSonde — Ping / 一括 記録 (ping_results.csv)",
        f"エクスポート日時: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"件数: {len(rows)}",
        "=" * 60,
        "",
    ]
    if not rows:
        lines.append("(記録なし)")
    for r in rows:
        ts = _val(r, "timestamp", "").replace("T", " ")
        lines.append(f"[{ts}] {r.get('name') or r.get('host')} ({_val(r, 'host', '')})")
        lines.append(
            f"    送信/受信: {_val(r, 'sent', '0')}/{_val(r, 'received', '0')}   "
            f"ロス: {_val(r, 'loss_pct', '0')}%   "
            f"RTT min/avg/max: {_val(r, 'rtt_min')}/{_val(r, 'rtt_avg')}/{_val(r, 'rtt_max')} ms   "
            f"ホップ: {_val(r, 'hops')}"
        )
        if r.get("note"):
            lines.append(f"    メモ: {r['note']}")
        hop_lines = _hop_lines(r.get("trace", ""))
        if hop_lines:
            lines.append("    経路 (tracert):")
            lines.extend(hop_lines)
        lines.append("")
    return "\n".join(lines)


def render_trace_report() -> str:
    """Build a readable text report of the traceroute session records."""
    rows = load_trace_results()
    lines = [
        "NetSonde — 経路 (tracert) 記録 (trace_results.csv)",
        f"エクスポート日時: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"件数: {len(rows)}",
        "=" * 60,
        "",
    ]
    if not rows:
        lines.append("(記録なし)")
    for r in rows:
        ts = _val(r, "timestamp", "").replace("T", " ")
        reached = "到達" if r.get("reached") == "yes" else "未到達"
        lines.append(
            f"[{ts}] {r.get('name') or r.get('host')} ({_val(r, 'host', '')})   "
            f"ホップ: {_val(r, 'hops')}   {reached}"
        )
        if r.get("note"):
            lines.append(f"    メモ: {r['note']}")
        lines.extend(_hop_lines(r.get("trace", ""), indent="    "))
        lines.append("")
    return "\n".join(lines)


def render_route_compare() -> str:
    """Route-only snapshot of all registered targets, for before/after diffing.

    Deliberately excludes the *variable* parts (execution time, RTTs) and emits
    only ``hop → IP`` per target, using the **latest** traceroute recorded for
    each registered host. Two snapshots taken before and after a network change
    diff cleanly — any difference is a real route change. Targets are sorted by
    host so the output is order-independent.
    """
    latest: dict[str, dict[str, Any]] = {}
    for r in load_trace_results():  # appended chronologically -> last wins
        host = r.get("host")
        if host:
            latest[host] = r

    servers = sorted(load_servers(), key=lambda s: str(s.get("host", "")))
    lines = [
        "NetSonde 経路比較(ルートのみ)",
        "※ 応答時間・実行時刻は比較のため除外しています。",
        "※ 変更前後でこのファイルを diff すると、差分＝経路の変化です。",
        f"対象: {len(servers)} 件",
        "=" * 50,
        "",
    ]
    if not servers:
        lines.append("(登録サーバーがありません)")
    for s in servers:
        host = str(s.get("host", ""))
        name = s.get("name") or host
        lines.append(f"[{name}] {host}")
        rec = latest.get(host)
        try:
            hops = json.loads(rec["trace"]) if rec and rec.get("trace") else []
        except (json.JSONDecodeError, TypeError):
            hops = []
        if not hops:
            lines.append("   (経路記録なし — 先に「全登録先へ実行」してください)")
        else:
            for h in hops:
                lines.append(f"   {str(h.get('hop', '')):>2}  {h.get('ip') or '*'}")
        lines.append("")
    return "\n".join(lines)


def render_ping_compare() -> str:
    """Reachability-only snapshot of all registered targets, for before/after diffing.

    Like :func:`render_route_compare` but for ping: emits only 到達/未到達 per
    target (based on whether the **latest** run for that host received any reply),
    excluding the variable parts (RTTs, execution time, transient loss counts).
    Two snapshots before and after a change diff cleanly — any difference is a
    real reachability change. Sorted by host for order-independence.
    """
    latest: dict[str, dict[str, Any]] = {}
    for r in load_ping_results():  # appended chronologically -> last wins
        host = r.get("host")
        if host:
            latest[host] = r

    servers = sorted(load_servers(), key=lambda s: str(s.get("host", "")))
    lines = [
        "NetSonde 疎通比較(到達可否のみ)",
        "※ 応答時間・実行時刻・損失数は比較のため除外しています。",
        "※ 変更前後でこのファイルを diff すると、差分＝疎通状態の変化です。",
        f"対象: {len(servers)} 件",
        "=" * 50,
        "",
    ]
    if not servers:
        lines.append("(登録サーバーがありません)")
    for s in servers:
        host = str(s.get("host", ""))
        name = s.get("name") or host
        rec = latest.get(host)
        if not rec:
            status = "(記録なし — 先に「全登録先へ一括Ping」してください)"
        else:
            try:
                received = int(rec.get("received") or 0)
            except (TypeError, ValueError):
                received = 0
            status = "到達" if received > 0 else "未到達"
        lines.append(f"[{name}] {host}   {status}")
    lines.append("")
    return "\n".join(lines)


def write_export(basename: str, text: str) -> Path:
    """Write *text* to a timestamped .txt in the exports folder (UTF-8 + BOM, CRLF).

    UTF-8 with BOM and CRLF keep Japanese readable when opened in Notepad.
    """
    fname = f"netsonde_{basename}_{datetime.now():%Y%m%d_%H%M%S}.txt"
    path = export_dir() / fname
    path.write_text(text, encoding="utf-8-sig", newline="\r\n")
    return path


# --------------------------------------------------------------------------- #
# Settings
# --------------------------------------------------------------------------- #
def load_settings() -> dict[str, Any]:
    path = _path(SETTINGS_FILE)
    settings = dict(DEFAULT_SETTINGS)
    if path.is_file():
        try:
            stored = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                settings.update(stored)
        except (json.JSONDecodeError, OSError):
            pass
    return settings


def save_settings(settings: dict[str, Any]) -> dict[str, Any]:
    # Merge onto the *existing* stored settings so partial updates (e.g. only
    # {"skin": ...} or only {"max_mbps": ...}) don't clobber the other keys.
    merged = load_settings()
    merged.update(settings or {})
    try:
        merged["max_mbps"] = max(1, int(merged.get("max_mbps", 1000)))
    except (TypeError, ValueError):
        merged["max_mbps"] = DEFAULT_SETTINGS["max_mbps"]
    if not isinstance(merged.get("skin"), str):
        merged["skin"] = DEFAULT_SETTINGS["skin"]
    _path(SETTINGS_FILE).write_text(
        json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return merged

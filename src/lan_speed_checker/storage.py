"""Persistent storage for servers, results and settings.

Data lives under ``%APPDATA%\\LANBench\\`` on Windows so the app keeps working
after being packaged into an exe placed in a read-only location such as
``Program Files``. A ``LANBENCH_DATA_DIR`` environment variable overrides the
location (used by the tests).
"""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

APP_NAME = "LANBench"

SERVERS_FILE = "servers.json"
RESULTS_FILE = "results.csv"
PING_RESULTS_FILE = "ping_results.csv"
SETTINGS_FILE = "settings.json"

DEFAULT_SETTINGS: dict[str, Any] = {"max_mbps": 1000}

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
]


def data_dir() -> Path:
    """Return the writable data directory, creating it if needed."""
    override = os.environ.get("LANBENCH_DATA_DIR")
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
    merged = dict(DEFAULT_SETTINGS)
    merged.update(settings or {})
    try:
        merged["max_mbps"] = max(1, int(merged.get("max_mbps", 1000)))
    except (TypeError, ValueError):
        merged["max_mbps"] = DEFAULT_SETTINGS["max_mbps"]
    _path(SETTINGS_FILE).write_text(
        json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return merged

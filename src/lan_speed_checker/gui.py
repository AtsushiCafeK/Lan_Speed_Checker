"""GUI entry point: a Flask backend rendered inside a native pywebview window.

Run in development with::

    poetry run python -m lan_speed_checker.gui

The Flask server binds to an ephemeral port on ``127.0.0.1`` and runs on a
background thread; pywebview opens a native window pointed at it.
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.serving import make_server

from . import probes, storage


def resource_path(*parts: str) -> Path:
    """Resolve a bundled resource path for both dev and PyInstaller runs.

    Under PyInstaller the ``static`` folder is unpacked next to the package
    inside ``sys._MEIPASS``; in development it sits beside this module.
    """
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", "")) / "lan_speed_checker"
    else:
        base = Path(__file__).resolve().parent
    return base.joinpath(*parts)


STATIC_DIR = resource_path("static")

app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="/static")


@app.get("/")
def index() -> Any:
    return send_from_directory(str(STATIC_DIR), "index.html")


@app.get("/api/state")
def api_state() -> Any:
    status = probes.iperf_status()
    return jsonify(
        {
            "servers": storage.load_servers(),
            "settings": storage.load_settings(),
            "iperf": status,
        }
    )


@app.post("/api/servers")
def api_add_server() -> Any:
    body = request.get_json(silent=True) or {}
    host = (body.get("host") or "").strip()
    if not host:
        return jsonify({"error": "ホスト名を入力してください。"}), 400
    servers = storage.add_server(
        name=(body.get("name") or "").strip(),
        host=host,
        port=int(body.get("port") or probes.IPERF_DEFAULT_PORT),
    )
    return jsonify({"servers": servers})


@app.post("/api/servers/bulk")
def api_add_servers_bulk() -> Any:
    body = request.get_json(silent=True) or {}
    entries = storage.parse_bulk_servers(body.get("text") or "")
    if not entries:
        return jsonify({"error": "有効な行がありませんでした。", "added": 0, "servers": storage.load_servers()}), 400
    servers = storage.add_servers_bulk(entries)
    return jsonify({"added": len(entries), "servers": servers})


@app.delete("/api/servers")
def api_remove_server() -> Any:
    body = request.get_json(silent=True) or {}
    servers = storage.remove_server(
        host=(body.get("host") or "").strip(),
        port=int(body.get("port") or probes.IPERF_DEFAULT_PORT),
    )
    return jsonify({"servers": servers})


@app.post("/api/settings")
def api_settings() -> Any:
    body = request.get_json(silent=True) or {}
    settings = storage.save_settings(body)
    return jsonify({"settings": settings})


@app.get("/api/results")
def api_results() -> Any:
    return jsonify({"results": storage.load_results()})


@app.post("/api/ping")
def api_ping() -> Any:
    body = request.get_json(silent=True) or {}
    host = (body.get("host") or "").strip()
    if not host:
        return jsonify({"error": "ホスト名がありません。"}), 400
    timeout = int(body.get("timeout") or 1000)
    return jsonify(probes.run_ping_once(host, timeout_ms=timeout))


@app.post("/api/ping/batch")
def api_ping_batch() -> Any:
    body = request.get_json(silent=True) or {}
    host = (body.get("host") or "").strip()
    if not host:
        return jsonify({"error": "ホスト名がありません。"}), 400
    count = int(body.get("count") or 4)
    timeout = int(body.get("timeout") or 1000)
    return jsonify(probes.run_ping_batch(host, count=count, timeout_ms=timeout))


@app.post("/api/traceroute")
def api_traceroute() -> Any:
    body = request.get_json(silent=True) or {}
    host = (body.get("host") or "").strip()
    if not host:
        return jsonify({"error": "ホスト名がありません。"}), 400
    return jsonify(probes.run_traceroute(host))


@app.post("/api/ping/save")
def api_ping_save() -> Any:
    body = request.get_json(silent=True) or {}
    host = (body.get("host") or "").strip()
    if not host:
        return jsonify({"error": "ホスト名がありません。"}), 400
    row = storage.append_ping_result(
        name=(body.get("name") or host).strip(),
        host=host,
        sent=int(body.get("sent") or 0),
        received=int(body.get("received") or 0),
        loss_pct=float(body.get("loss_pct") or 0),
        rtt_min=body.get("rtt_min"),
        rtt_avg=body.get("rtt_avg"),
        rtt_max=body.get("rtt_max"),
        hops=body.get("hops"),
        note=(body.get("note") or "").strip(),
    )
    return jsonify({"saved": row})


@app.get("/api/ping/results")
def api_ping_results() -> Any:
    return jsonify({"results": storage.load_ping_results()})


@app.post("/api/measure")
def api_measure() -> Any:
    body = request.get_json(silent=True) or {}
    host = (body.get("host") or "").strip()
    if not host:
        return jsonify({"error": "ホスト名がありません。"}), 400

    name = (body.get("name") or host).strip()
    port = int(body.get("port") or probes.IPERF_DEFAULT_PORT)
    duration = int(body.get("duration") or 10)
    reverse = bool(body.get("reverse", False))

    iperf = probes.run_iperf(host, port=port, duration=duration, reverse=reverse)
    trace = probes.run_traceroute(host)

    direction = "download" if reverse else "upload"
    hop_count = len(trace.get("hops", [])) if trace.get("ok") else None
    storage.append_result(
        name=name,
        host=host,
        port=port,
        direction=direction,
        mbps=iperf.get("mbps"),
        hops=hop_count,
        error=iperf.get("error") or trace.get("error"),
    )

    both_failed = not iperf.get("ok") and not trace.get("ok")
    return jsonify(
        {
            "iperf": iperf,
            "traceroute": trace,
            "direction": direction,
            "both_failed": both_failed,
        }
    )


class _ServerThread(threading.Thread):
    """Run the Flask app on a background thread with a clean shutdown."""

    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        super().__init__(daemon=True)
        self._server = make_server(host, port, app, threaded=True)
        self.port = self._server.socket.getsockname()[1]

    def run(self) -> None:
        self._server.serve_forever()

    def shutdown(self) -> None:
        self._server.shutdown()


def main() -> None:
    import webview

    server = _ServerThread()
    server.start()

    window = webview.create_window(
        "LAN Bench",
        url=f"http://127.0.0.1:{server.port}/",
        width=960,
        height=760,
        min_size=(760, 620),
        background_color="#0d0a05",
    )

    def _on_closed() -> None:
        server.shutdown()

    window.events.closed += _on_closed
    webview.start()


if __name__ == "__main__":
    main()

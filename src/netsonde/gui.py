"""GUI entry point: a Flask backend rendered inside a native pywebview window.

Run in development with::

    poetry run python -m netsonde.gui

The Flask server binds to an ephemeral port on ``127.0.0.1`` and runs on a
background thread; pywebview opens a native window pointed at it.
"""

from __future__ import annotations

import os
import subprocess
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
        base = Path(getattr(sys, "_MEIPASS", "")) / "netsonde"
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
    max_hops = int(body.get("max_hops") or 30)
    return jsonify(probes.run_traceroute(host, max_hops=max_hops))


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
        trace=body.get("trace") if isinstance(body.get("trace"), list) else None,
    )
    return jsonify({"saved": row})


@app.get("/api/ping/results")
def api_ping_results() -> Any:
    return jsonify({"results": storage.load_ping_results()})


@app.post("/api/export/history")
def api_export_history() -> Any:
    path = storage.write_export("history", storage.render_results_report())
    return jsonify({"path": str(path), "count": len(storage.load_results())})


@app.post("/api/export/ping")
def api_export_ping() -> Any:
    path = storage.write_export("ping", storage.render_ping_report())
    return jsonify({"path": str(path), "count": len(storage.load_ping_results())})


@app.post("/api/trace/save")
def api_trace_save() -> Any:
    body = request.get_json(silent=True) or {}
    host = (body.get("host") or "").strip()
    if not host:
        return jsonify({"error": "ホスト名がありません。"}), 400
    row = storage.append_trace_result(
        name=(body.get("name") or host).strip(),
        host=host,
        hops=body.get("hops"),
        reached=bool(body.get("reached")),
        note=(body.get("note") or "").strip(),
        trace=body.get("trace") if isinstance(body.get("trace"), list) else None,
    )
    return jsonify({"saved": row})


@app.get("/api/trace/results")
def api_trace_results() -> Any:
    return jsonify({"results": storage.load_trace_results()})


@app.post("/api/export/trace")
def api_export_trace() -> Any:
    path = storage.write_export("trace", storage.render_trace_report())
    return jsonify({"path": str(path), "count": len(storage.load_trace_results())})


@app.post("/api/export/routes")
def api_export_routes() -> Any:
    # Route-only snapshot (no timestamps/RTT) for diffing routes before/after a change.
    path = storage.write_export("routes", storage.render_route_compare())
    return jsonify({"path": str(path), "count": len(storage.load_servers())})


@app.post("/api/export/ping-compare")
def api_export_ping_compare() -> Any:
    # Reachability-only snapshot (no timestamps/RTT) for diffing 疎通 before/after.
    path = storage.write_export("ping_compare", storage.render_ping_compare())
    return jsonify({"path": str(path), "count": len(storage.load_servers())})


def _open_in_explorer(folder: Path) -> bool:
    """Open *folder* in Windows Explorer, launching explorer.exe in its own process.

    This endpoint runs on a Flask worker thread, where ``os.startfile`` /
    ShellExecute can report success without actually opening a window. Spawning
    ``explorer.exe`` as a separate process avoids that thread's shell/COM state.
    ``os.startfile`` is kept only as a last-resort fallback. The caller also
    returns the path so the UI can show it if the window doesn't surface.
    """
    path = os.path.normpath(str(folder))
    # Open the folder directly so the user lands inside it and sees the .txt
    # files (exports live under Documents\NetSonde\exports, which Explorer opens
    # fine). Fall back to /select (opens the parent with the folder highlighted),
    # then os.startfile.
    try:
        subprocess.Popen(["explorer", path])
        return True
    except OSError:
        pass
    try:
        subprocess.Popen(f'explorer /select,"{path}"')
        return True
    except OSError:
        pass
    try:
        os.startfile(path)  # type: ignore[attr-defined]  # Windows only
        return True
    except OSError:
        return False


@app.post("/api/export/reveal")
def api_export_reveal() -> Any:
    folder = storage.export_dir()
    return jsonify({"opened": _open_in_explorer(folder), "path": str(folder)})


@app.post("/api/measure")
def api_measure() -> Any:
    body = request.get_json(silent=True) or {}
    host = (body.get("host") or "").strip()
    if not host:
        return jsonify({"error": "ホスト名がありません。"}), 400

    name = (body.get("name") or host).strip()
    port = int(body.get("port") or probes.IPERF_DEFAULT_PORT)
    duration = int(body.get("duration") or 10)

    # direction: "up" (client->server), "down" (server->client, iperf -R), or
    # "both". Each direction is a separate iperf3 run — a single run only ever
    # measures one direction (sum_sent/sum_received are two views of the same
    # stream, not independent up/down figures).
    direction = (body.get("direction") or "").strip().lower()
    if direction not in ("up", "down", "both"):
        direction = "down" if body.get("reverse") else "up"  # backward compat

    upload = None
    download = None
    if direction in ("up", "both"):
        upload = probes.run_iperf(host, port=port, duration=duration, reverse=False)
    if direction in ("down", "both"):
        download = probes.run_iperf(host, port=port, duration=duration, reverse=True)

    trace = probes.run_traceroute(host)
    hop_count = len(trace.get("hops", [])) if trace.get("ok") else None

    # One history row per direction actually measured.
    for label, result in (("upload", upload), ("download", download)):
        if result is not None:
            storage.append_result(
                name=name,
                host=host,
                port=port,
                direction=label,
                mbps=result.get("mbps"),
                hops=hop_count,
                error=result.get("error") or trace.get("error"),
            )

    errors = []
    if upload is not None and not upload.get("ok"):
        errors.append("上り: " + str(upload.get("error")))
    if download is not None and not download.get("ok"):
        errors.append("下り: " + str(download.get("error")))

    iperf_ok = (upload is not None and upload.get("ok")) or (
        download is not None and download.get("ok")
    )
    both_failed = not iperf_ok and not trace.get("ok")

    return jsonify(
        {
            "direction": direction,
            "upload": upload,
            "download": download,
            "iperf_ok": iperf_ok,
            "iperf_error": " / ".join(errors) or None,
            "traceroute": trace,
            "both_failed": both_failed,
        }
    )


# --------------------------------------------------------------------------- #
# Live (streaming) measurement — the GUI polls /api/measure/progress so the
# gauge updates every second instead of only when the whole run finishes.
# --------------------------------------------------------------------------- #
def _idle_measure_state() -> dict[str, Any]:
    # All keys are pre-created so the polling endpoint never serialises a dict
    # that the worker thread is growing.
    return {
        "running": False,
        "done": True,
        "phase": "idle",
        "direction": None,
        "host": None,
        "current_mbps": None,
        "elapsed": 0,
        "upload": None,
        "download": None,
        "traceroute": None,
        "iperf_ok": False,
        "iperf_error": None,
        "both_failed": False,
        "error": None,
    }


_measure_lock = threading.Lock()
_measure_state: dict[str, Any] = _idle_measure_state()


def _run_measurement(state, host, port, duration, direction, name) -> None:
    def on_interval(mbps, elapsed):
        state["current_mbps"] = mbps
        if elapsed is not None:
            state["elapsed"] = round(elapsed, 1)

    try:
        upload = download = None
        if direction in ("up", "both"):
            state.update(phase="upload", current_mbps=None, elapsed=0)
            upload = probes.run_iperf_stream(
                host, port=port, duration=duration, reverse=False, on_interval=on_interval
            )
            state["upload"] = upload
        if direction in ("down", "both"):
            state.update(phase="download", current_mbps=None, elapsed=0)
            download = probes.run_iperf_stream(
                host, port=port, duration=duration, reverse=True, on_interval=on_interval
            )
            state["download"] = download

        state.update(phase="traceroute", current_mbps=None)
        trace = probes.run_traceroute(host)
        state["traceroute"] = trace
        hop_count = len(trace.get("hops", [])) if trace.get("ok") else None

        for label, result in (("upload", upload), ("download", download)):
            if result is not None:
                storage.append_result(
                    name=name,
                    host=host,
                    port=port,
                    direction=label,
                    mbps=result.get("mbps"),
                    hops=hop_count,
                    error=result.get("error") or trace.get("error"),
                )

        errors = []
        if upload is not None and not upload.get("ok"):
            errors.append("上り: " + str(upload.get("error")))
        if download is not None and not download.get("ok"):
            errors.append("下り: " + str(download.get("error")))
        iperf_ok = (upload is not None and upload.get("ok")) or (
            download is not None and download.get("ok")
        )
        state["iperf_ok"] = bool(iperf_ok)
        state["iperf_error"] = " / ".join(errors) or None
        state["both_failed"] = (not iperf_ok) and (not trace.get("ok"))
    except Exception as exc:  # defensive: never leave the UI polling forever
        state["error"] = str(exc)
    finally:
        state.update(phase="done", current_mbps=None, running=False, done=True)


@app.post("/api/measure/start")
def api_measure_start() -> Any:
    global _measure_state
    body = request.get_json(silent=True) or {}
    host = (body.get("host") or "").strip()
    if not host:
        return jsonify({"error": "ホスト名がありません。"}), 400

    with _measure_lock:
        if _measure_state.get("running"):
            return jsonify({"error": "計測中です。"}), 409
        direction = (body.get("direction") or "").strip().lower()
        if direction not in ("up", "down", "both"):
            direction = "down" if body.get("reverse") else "up"
        state = _idle_measure_state()
        state.update(running=True, done=False, phase="start", direction=direction, host=host)
        _measure_state = state

    name = (body.get("name") or host).strip()
    port = int(body.get("port") or probes.IPERF_DEFAULT_PORT)
    duration = int(body.get("duration") or 10)
    threading.Thread(
        target=_run_measurement,
        args=(state, host, port, duration, direction, name),
        daemon=True,
    ).start()
    return jsonify({"started": True})


@app.get("/api/measure/progress")
def api_measure_progress() -> Any:
    return jsonify(dict(_measure_state))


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
        "NetSonde",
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

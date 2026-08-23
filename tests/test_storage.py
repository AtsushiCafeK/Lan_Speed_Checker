"""Storage tests — NETSONDE_DATA_DIR redirects all files to a temp dir."""

from __future__ import annotations

import pytest

from netsonde import storage


@pytest.fixture(autouse=True)
def _isolated_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("NETSONDE_DATA_DIR", str(tmp_path))
    return tmp_path


def test_servers_roundtrip():
    assert storage.load_servers() == []
    storage.add_server("office", "192.168.1.10", 5201)
    storage.add_server("lab", "10.0.0.5", 5202)
    servers = storage.load_servers()
    assert {s["host"] for s in servers} == {"192.168.1.10", "10.0.0.5"}


def test_add_server_dedupes_same_endpoint():
    storage.add_server("first", "192.168.1.10", 5201)
    storage.add_server("second", "192.168.1.10", 5201)
    servers = storage.load_servers()
    assert len(servers) == 1
    assert servers[0]["name"] == "second"


def test_remove_server():
    storage.add_server("office", "192.168.1.10", 5201)
    storage.remove_server("192.168.1.10", 5201)
    assert storage.load_servers() == []


def test_results_append_and_load():
    storage.append_result("office", "192.168.1.10", 5201, "upload", 940.5, 4, None)
    storage.append_result("office", "192.168.1.10", 5201, "download", None, None, "failed")
    rows = storage.load_results()
    assert len(rows) == 2
    assert rows[0]["mbps"] == "940.5"
    assert rows[1]["error"] == "failed"
    assert rows[1]["mbps"] == ""


def test_settings_defaults_and_save():
    assert storage.load_settings()["max_mbps"] == 1000
    storage.save_settings({"max_mbps": 2500})
    assert storage.load_settings()["max_mbps"] == 2500


def test_settings_rejects_invalid_max():
    saved = storage.save_settings({"max_mbps": "not-a-number"})
    assert saved["max_mbps"] == 1000


def test_settings_default_skin_and_partial_update():
    assert storage.load_settings()["skin"] == "amber"  # default
    storage.save_settings({"max_mbps": 2500})
    storage.save_settings({"skin": "light"})  # partial update must not clobber max_mbps
    s = storage.load_settings()
    assert s["max_mbps"] == 2500
    assert s["skin"] == "light"


def test_parse_bulk_servers_formats():
    text = """
    # コメント行は無視
    192.168.1.1,コアルーター
    192.168.1.2, L2スイッチ 1F
    192.168.1.10 会議室AP
    10.0.0.5:5202,計測サーバー

    192.168.1.20
    """
    entries = storage.parse_bulk_servers(text)
    assert len(entries) == 5
    assert entries[0] == {"name": "コアルーター", "host": "192.168.1.1", "port": 5201}
    assert entries[1]["name"] == "L2スイッチ 1F"
    assert entries[2] == {"name": "会議室AP", "host": "192.168.1.10", "port": 5201}
    assert entries[3] == {"name": "計測サーバー", "host": "10.0.0.5", "port": 5202}
    assert entries[4]["name"] == "192.168.1.20"  # memo defaults to host


def test_add_servers_bulk_dedupes():
    storage.add_server("old", "192.168.1.1", 5201)
    storage.add_servers_bulk(
        [
            {"name": "router", "host": "192.168.1.1", "port": 5201},  # replaces "old"
            {"name": "sw", "host": "192.168.1.2", "port": 5201},
        ]
    )
    servers = storage.load_servers()
    assert len(servers) == 2
    router = next(s for s in servers if s["host"] == "192.168.1.1")
    assert router["name"] == "router"


def test_render_results_report_includes_rows():
    storage.append_result("office", "192.168.1.10", 5201, "upload", 940.5, 4, None)
    report = storage.render_results_report()
    assert "帯域計測履歴" in report
    assert "件数: 1" in report
    assert "192.168.1.10" in report
    assert "940.5 Mbps" in report


def test_trace_results_append_load_and_report():
    hops = [
        {"hop": 1, "host": "gw", "ip": "192.168.1.1", "times_ms": [1, 1, 1], "timeout": False},
        {"hop": 2, "host": "10.0.0.9", "ip": "10.0.0.9", "times_ms": [5, 6, 5], "timeout": False},
    ]
    storage.append_trace_result("core", "10.0.0.9", hops=2, reached=True, note="経路確認", trace=hops)
    storage.append_trace_result("dead", "10.0.0.250", hops=None, reached=False, note="", trace=None)
    rows = storage.load_trace_results()
    assert len(rows) == 2
    assert rows[0]["reached"] == "yes"
    assert rows[1]["reached"] == "no"

    report = storage.render_trace_report()
    assert "経路 (tracert) 記録" in report
    assert "到達" in report and "未到達" in report
    assert "192.168.1.1" in report  # hop detail rendered


def test_render_route_compare_is_route_only_and_latest():
    storage.add_server("router", "192.168.1.1", 5201)
    storage.add_server("nas", "192.168.1.20", 5201)  # no trace record -> "記録なし"
    # older record for router, then a newer one that should win
    storage.append_trace_result(
        "router", "192.168.1.1", hops=1, reached=True,
        trace=[{"hop": 1, "host": "x", "ip": "10.9.9.9", "times_ms": [9], "timeout": False}],
    )
    storage.append_trace_result(
        "router", "192.168.1.1", hops=2, reached=True,
        trace=[
            {"hop": 1, "host": "gw", "ip": "192.168.1.254", "times_ms": [1, 1, 1], "timeout": False},
            {"hop": 2, "host": "*", "ip": None, "times_ms": [], "timeout": True},
        ],
    )
    out = storage.render_route_compare()
    assert "経路比較" in out
    assert "192.168.1.254" in out          # latest route
    assert "10.9.9.9" not in out           # older record superseded
    assert " 2  *" in out                  # timeout hop kept as * (route shape)
    assert "ms" not in out and "RTT" not in out and "エクスポート日時" not in out  # variable data excluded
    assert "(経路記録なし" in out          # nas has no trace


def test_render_ping_compare_reachability_only():
    storage.add_server("router", "192.168.1.1", 5201)
    storage.add_server("dead", "192.168.1.9", 5201)
    storage.add_server("nas", "192.168.1.20", 5201)  # no ping record -> 記録なし
    # older record says dead reachable; newer says unreachable -> newer wins
    storage.append_ping_result("router", "192.168.1.1", sent=4, received=4, loss_pct=0.0,
                               rtt_min=1, rtt_avg=2, rtt_max=3, hops=None)
    storage.append_ping_result("dead", "192.168.1.9", sent=4, received=2, loss_pct=50.0,
                               rtt_min=1, rtt_avg=1, rtt_max=1, hops=None)
    storage.append_ping_result("dead", "192.168.1.9", sent=4, received=0, loss_pct=100.0,
                               rtt_min=None, rtt_avg=None, rtt_max=None, hops=None)
    out = storage.render_ping_compare()
    assert "疎通比較" in out
    assert "[router] 192.168.1.1   到達" in out
    assert "[dead] 192.168.1.9   未到達" in out       # latest run superseded the reachable one
    assert "記録なし" in out                           # nas
    assert "ms" not in out and "RTT" not in out and "ロス:" not in out  # variable data excluded


def test_ping_result_with_trace_in_report():
    hops = [
        {"hop": 1, "host": "gw", "ip": "192.168.1.1", "times_ms": [1, 1, 1], "timeout": False},
        {"hop": 2, "host": "*", "ip": None, "times_ms": [], "timeout": True},
    ]
    storage.append_ping_result(
        "router", "192.168.1.1", sent=3, received=3, loss_pct=0.0,
        rtt_min=1, rtt_avg=1, rtt_max=1, hops=2, note="", trace=hops,
    )
    rows = storage.load_ping_results()
    assert rows[-1]["trace"]  # JSON string stored
    report = storage.render_ping_report()
    assert "経路 (tracert):" in report
    assert "192.168.1.1" in report
    assert "* * *" in report  # timed-out hop rendered


def test_render_ping_report_includes_rows_and_note():
    storage.append_ping_result(
        "router", "192.168.1.1", sent=4, received=3, loss_pct=25.0,
        rtt_min=1, rtt_avg=2.5, rtt_max=8, hops=2, note="lobby AP",
    )
    report = storage.render_ping_report()
    assert "Ping / 一括 記録" in report
    assert "送信/受信: 4/3" in report
    assert "ロス: 25.0%" in report
    assert "メモ: lobby AP" in report


def test_write_export_creates_file():
    path = storage.write_export("history", "hello\nworld")
    assert path.exists()
    assert path.suffix == ".txt"
    assert path.parent.name == "exports"
    # UTF-8 BOM + CRLF for Notepad friendliness
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in raw


def test_ping_results_append_and_load():
    storage.append_ping_result(
        "router", "192.168.1.1", sent=10, received=9, loss_pct=10.0,
        rtt_min=1, rtt_avg=2.5, rtt_max=8, hops=1, note="lobby AP",
    )
    storage.append_ping_result(
        "dead", "10.0.0.9", sent=5, received=0, loss_pct=100.0,
        rtt_min=None, rtt_avg=None, rtt_max=None, hops=None, note="",
    )
    rows = storage.load_ping_results()
    assert len(rows) == 2
    assert rows[0]["received"] == "9"
    assert rows[0]["note"] == "lobby AP"
    assert rows[1]["loss_pct"] == "100.0"
    assert rows[1]["rtt_avg"] == ""

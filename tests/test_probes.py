"""Unit tests for probes — subprocess is mocked so no real iperf3/tracert needed."""

from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace

import pytest

from netsonde import probes


def _completed(stdout: str = "", stderr: str = "", returncode: int = 0):
    return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


# --------------------------------------------------------------------------- #
# find_exe
# --------------------------------------------------------------------------- #
def test_find_exe_prefers_local_file(tmp_path, monkeypatch):
    local = tmp_path / "iperf3.exe"
    local.write_text("stub")
    monkeypatch.setattr(probes, "app_dir", lambda: tmp_path)
    monkeypatch.setattr(probes.sys, "platform", "win32")
    assert probes.find_exe("iperf3") == str(local)


def test_find_exe_falls_back_to_path(tmp_path, monkeypatch):
    monkeypatch.setattr(probes, "app_dir", lambda: tmp_path)
    monkeypatch.setattr(probes.shutil, "which", lambda name: "/usr/bin/" + name)
    assert probes.find_exe("iperf3") == "/usr/bin/iperf3"


def test_find_exe_returns_none_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(probes, "app_dir", lambda: tmp_path)
    monkeypatch.setattr(probes.shutil, "which", lambda name: None)
    assert probes.find_exe("iperf3") is None


# --------------------------------------------------------------------------- #
# run_iperf
# --------------------------------------------------------------------------- #
IPERF_OK = json.dumps(
    {
        "end": {
            "sum_sent": {"bits_per_second": 940_000_000},
            "sum_received": {"bits_per_second": 935_500_000},
        }
    }
)


def test_run_iperf_parses_throughput(monkeypatch):
    monkeypatch.setattr(probes, "find_exe", lambda name: "iperf3")
    monkeypatch.setattr(probes.subprocess, "run", lambda *a, **k: _completed(stdout=IPERF_OK))
    result = probes.run_iperf("10.0.0.2", duration=1)
    assert result["ok"] is True
    assert result["mbps"] == pytest.approx(935.5)
    assert result["sent_mbps"] == pytest.approx(940.0)
    assert result["recv_mbps"] == pytest.approx(935.5)
    assert result["error"] is None


def test_run_iperf_missing_exe(monkeypatch):
    monkeypatch.setattr(probes, "find_exe", lambda name: None)
    result = probes.run_iperf("10.0.0.2")
    assert result["ok"] is False
    assert result["mbps"] is None
    assert "iperf3" in result["error"]


def test_run_iperf_reports_iperf_error(monkeypatch):
    monkeypatch.setattr(probes, "find_exe", lambda name: "iperf3")
    err = json.dumps({"error": "unable to connect to server: Connection refused"})
    monkeypatch.setattr(probes.subprocess, "run", lambda *a, **k: _completed(stdout=err))
    result = probes.run_iperf("10.0.0.2")
    assert result["ok"] is False
    assert "Connection refused" in result["error"]


def test_run_iperf_handles_invalid_output(monkeypatch):
    monkeypatch.setattr(probes, "find_exe", lambda name: "iperf3")
    monkeypatch.setattr(
        probes.subprocess, "run", lambda *a, **k: _completed(stdout="not json", stderr="boom")
    )
    result = probes.run_iperf("10.0.0.2")
    assert result["ok"] is False
    assert result["error"] == "boom"


def test_run_iperf_handles_timeout(monkeypatch):
    monkeypatch.setattr(probes, "find_exe", lambda name: "iperf3")

    def _raise(*a, **k):
        raise subprocess.TimeoutExpired(cmd="iperf3", timeout=1)

    monkeypatch.setattr(probes.subprocess, "run", _raise)
    result = probes.run_iperf("10.0.0.2", duration=1)
    assert result["ok"] is False
    assert "タイムアウト" in result["error"]


def test_run_iperf_reverse_appends_flag(monkeypatch):
    captured = {}

    def _fake_run(cmd, *a, **k):
        captured["cmd"] = cmd
        return _completed(stdout=IPERF_OK)

    monkeypatch.setattr(probes, "find_exe", lambda name: "iperf3")
    monkeypatch.setattr(probes.subprocess, "run", _fake_run)
    probes.run_iperf("10.0.0.2", reverse=True)
    assert "-R" in captured["cmd"]


# --------------------------------------------------------------------------- #
# run_iperf_stream (--json-stream, live intervals)
# --------------------------------------------------------------------------- #
IPERF_STREAM_LINES = [
    '{"event":"start","data":{}}',
    '{"event":"interval","data":{"sum":{"end":1.0,"bits_per_second":940000000.0}}}',
    '{"event":"interval","data":{"sum":{"end":2.0,"bits_per_second":950000000.0}}}',
    '{"event":"end","data":{"sum_sent":{"bits_per_second":945000000.0},'
    '"sum_received":{"bits_per_second":940000000.0}}}',
]


def test_consume_iperf_stream_intervals_and_summary():
    seen = []
    r = probes._consume_iperf_stream(
        IPERF_STREAM_LINES, reverse=False, on_interval=lambda m, e: seen.append((m, e))
    )
    assert seen == [(940.0, 1.0), (950.0, 2.0)]  # live per-second callbacks
    assert r["ok"] is True
    assert r["recv_mbps"] == pytest.approx(940.0)
    assert r["sent_mbps"] == pytest.approx(945.0)
    assert r["mbps"] == pytest.approx(940.0)  # primary = receiver side


def test_consume_iperf_stream_error():
    lines = [
        '{"event":"error","data":"unable to connect to server: Connection refused"}',
        '{"event":"end","data":{}}',
    ]
    r = probes._consume_iperf_stream(lines, reverse=True)
    assert r["ok"] is False
    assert "Connection refused" in r["error"]
    assert r["mbps"] is None


def test_run_iperf_stream_missing_exe(monkeypatch):
    monkeypatch.setattr(probes, "find_exe", lambda name: None)
    r = probes.run_iperf_stream("10.0.0.2")
    assert r["ok"] is False
    assert "iperf3" in r["error"]


# --------------------------------------------------------------------------- #
# traceroute parsing
# --------------------------------------------------------------------------- #
TRACERT_SAMPLE = """
Tracing route to example.com [93.184.216.34]
over a maximum of 30 hops:

  1     1 ms    <1 ms     1 ms  192.168.1.1
  2     *        *        *     Request timed out.
  3    10 ms    11 ms     9 ms  gw.example.net [203.0.113.9]
  4    12 ms    12 ms    13 ms  93.184.216.34

Trace complete.
"""


def test_parse_traceroute_extracts_hops():
    hops = probes.parse_traceroute(TRACERT_SAMPLE)
    assert len(hops) == 4

    assert hops[0]["hop"] == 1
    assert hops[0]["ip"] == "192.168.1.1"
    assert hops[0]["times_ms"] == [1, 1, 1]
    assert hops[0]["timeout"] is False

    assert hops[1]["timeout"] is True
    assert hops[1]["times_ms"] == []

    assert hops[2]["host"] == "gw.example.net"
    assert hops[2]["ip"] == "203.0.113.9"
    assert hops[2]["times_ms"] == [10, 11, 9]

    assert hops[3]["ip"] == "93.184.216.34"
    assert hops[3]["host"] == "93.184.216.34"


def test_run_traceroute_success(monkeypatch):
    monkeypatch.setattr(probes, "find_exe", lambda name: "tracert")
    monkeypatch.setattr(
        probes.subprocess, "run", lambda *a, **k: _completed(stdout=TRACERT_SAMPLE)
    )
    result = probes.run_traceroute("example.com")
    assert result["ok"] is True
    assert len(result["hops"]) == 4
    assert result["error"] is None


def test_run_traceroute_empty_output(monkeypatch):
    monkeypatch.setattr(probes, "find_exe", lambda name: "tracert")
    monkeypatch.setattr(
        probes.subprocess, "run", lambda *a, **k: _completed(stdout="", stderr="bad host")
    )
    result = probes.run_traceroute("nope")
    assert result["ok"] is False
    assert result["error"] == "bad host"


# --------------------------------------------------------------------------- #
# ping parsing
# --------------------------------------------------------------------------- #
def test_parse_ping_english_reply():
    out = "Reply from 192.168.1.1: bytes=32 time=5ms TTL=64"
    s = probes.parse_ping(out)
    assert s["reply"] is True
    assert s["rtt_ms"] == 5
    assert s["ttl"] == 64


def test_parse_ping_japanese_reply_submillisecond():
    out = "192.168.1.1 からの応答: バイト数 =32 時間 <1ms TTL=128"
    s = probes.parse_ping(out)
    assert s["reply"] is True
    assert s["rtt_ms"] == 0  # "<1ms" -> sub-millisecond
    assert s["ttl"] == 128


def test_parse_ping_timeout():
    for out in ("Request timed out.", "要求がタイムアウトしました。"):
        s = probes.parse_ping(out)
        assert s["reply"] is False
        assert s["rtt_ms"] is None
        assert s["ttl"] is None


def test_parse_ping_unreachable_is_not_a_reply():
    out = "Reply from 192.168.1.9: Destination host unreachable."
    s = probes.parse_ping(out)
    assert s["reply"] is False


def test_parse_ping_dns_failure_sets_error():
    s = probes.parse_ping("Ping request could not find host nope. Please check the name")
    assert s["reply"] is False
    assert s["error"] is not None


def test_run_ping_once_uses_parser(monkeypatch):
    monkeypatch.setattr(
        probes.subprocess,
        "run",
        lambda *a, **k: _completed(stdout="Reply from 10.0.0.1: bytes=32 time=2ms TTL=64"),
    )
    s = probes.run_ping_once("10.0.0.1")
    assert s["reply"] is True
    assert s["rtt_ms"] == 2


def test_run_ping_batch_aggregates(monkeypatch):
    # 4 pings: reply 10ms, timeout, reply 20ms, reply 30ms -> 3/4 received, 25% loss
    samples = iter(
        [
            {"reply": True, "rtt_ms": 10, "ttl": 64, "error": None},
            {"reply": False, "rtt_ms": None, "ttl": None, "error": None},
            {"reply": True, "rtt_ms": 20, "ttl": 64, "error": None},
            {"reply": True, "rtt_ms": 30, "ttl": 64, "error": None},
        ]
    )
    monkeypatch.setattr(probes, "run_ping_once", lambda *a, **k: next(samples))
    r = probes.run_ping_batch("10.0.0.1", count=4)
    assert r["sent"] == 4
    assert r["received"] == 3
    assert r["loss_pct"] == 25.0
    assert r["rtt_min"] == 10
    assert r["rtt_max"] == 30
    assert r["rtt_avg"] == 20.0
    assert r["alive"] is True
    assert r["samples"] == [10, None, 20, 30]


def test_run_ping_batch_all_dead(monkeypatch):
    monkeypatch.setattr(
        probes, "run_ping_once", lambda *a, **k: {"reply": False, "rtt_ms": None, "ttl": None, "error": None}
    )
    r = probes.run_ping_batch("10.0.0.9", count=3)
    assert r["received"] == 0
    assert r["loss_pct"] == 100.0
    assert r["rtt_avg"] is None
    assert r["alive"] is False

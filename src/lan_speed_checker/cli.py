"""Command-line front end (prototype / headless use).

Examples::

    poetry run python -m lan_speed_checker.cli measure 192.168.1.10
    poetry run python -m lan_speed_checker.cli servers
    poetry run python -m lan_speed_checker.cli add-server office 192.168.1.10
"""

from __future__ import annotations

import argparse
import sys

from . import probes, storage


def _cmd_measure(args: argparse.Namespace) -> int:
    status = probes.iperf_status()
    if not status["found"]:
        print("[!] iperf3 が見つかりません。exe と同じフォルダに置くか PATH を通してください。")
        return 2

    print(f"iperf3: {status['path']}")
    print(f"計測中: {args.host}:{args.port} ({'download' if args.reverse else 'upload'}) ...")
    result = probes.run_iperf(
        args.host, port=args.port, duration=args.duration, reverse=args.reverse
    )
    if result["ok"]:
        print(f"  帯域: {result['mbps']} Mbps")
        if result.get("sent_mbps") is not None:
            print(f"    up(sent):   {result['sent_mbps']} Mbps")
        if result.get("recv_mbps") is not None:
            print(f"    down(recv): {result['recv_mbps']} Mbps")
    else:
        print(f"  [!] {result['error']}")

    print(f"経路 (traceroute) {args.host} ...")
    trace = probes.run_traceroute(args.host)
    if trace["ok"]:
        for hop in trace["hops"]:
            times = "  ".join(f"{t}ms" for t in hop["times_ms"]) or "*"
            print(f"  {hop['hop']:>2}  {hop['host']:<24} {times}")
    else:
        print(f"  [!] {trace['error']}")

    storage.append_result(
        name=args.host,
        host=args.host,
        port=args.port,
        direction="download" if args.reverse else "upload",
        mbps=result.get("mbps"),
        hops=len(trace["hops"]) if trace["ok"] else None,
        error=result.get("error") or trace.get("error"),
    )
    return 0 if result["ok"] else 1


def _cmd_servers(_: argparse.Namespace) -> int:
    servers = storage.load_servers()
    if not servers:
        print("(登録サーバーなし)")
        return 0
    for s in servers:
        print(f"  {s.get('name'):<20} {s.get('host')}:{s.get('port')}")
    return 0


def _cmd_add_server(args: argparse.Namespace) -> int:
    servers = storage.add_server(args.name, args.host, args.port)
    print(f"登録しました。現在 {len(servers)} 件。")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lan-speed-checker",
        description="LAN 帯域(iperf3)と経路(traceroute)を計測する CLI。",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    m = sub.add_parser("measure", help="サーバーに対して計測する")
    m.add_argument("host", help="iperf3 サーバーのホスト名 / IP")
    m.add_argument("-p", "--port", type=int, default=probes.IPERF_DEFAULT_PORT)
    m.add_argument("-t", "--duration", type=int, default=10, help="計測秒数")
    m.add_argument("-R", "--reverse", action="store_true", help="ダウンロード方向で計測")
    m.set_defaults(func=_cmd_measure)

    ls = sub.add_parser("servers", help="登録済みサーバー一覧")
    ls.set_defaults(func=_cmd_servers)

    a = sub.add_parser("add-server", help="サーバーを登録")
    a.add_argument("name")
    a.add_argument("host")
    a.add_argument("port", nargs="?", type=int, default=probes.IPERF_DEFAULT_PORT)
    a.set_defaults(func=_cmd_add_server)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

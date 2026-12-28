"""Fit4GB command-line interface."""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .badge import make_badge
from .core import format_bytes, machine_info, parse_budget, run_check
from .doctor import format_report, scan


def _report_card(result) -> str:
    passed = result.status == "pass"
    # ASCII only: check/cross marks render as tofu boxes in
    # older Windows PowerShell fonts (seen on the reference laptop).
    verdict = "PASS" if passed else "FAIL"
    if result.status == "over_budget":
        reason = "over budget" + (" (killed to protect the machine)"
                                  if result.killed_for_budget else "")
    elif result.status == "timeout":
        reason = "timed out"
    elif result.status == "command_failed":
        reason = f"command exited with code {result.exit_code}"
    else:
        reason = "within budget"
    bar_len = 30
    frac = (result.peak_bytes / result.budget_bytes
            if result.budget_bytes else 0)
    filled = min(bar_len, int(round(frac * bar_len)))
    bar = "#" * filled + "-" * (bar_len - filled)
    lines = [
        "+--------------------------------------------------+",
        f"| Fit4GB check: {verdict:<33} |",
        "+--------------------------------------------------+",
        f"  Command : {' '.join(result.command)}",
        f"  Peak RAM: {format_bytes(result.peak_bytes)} "
        f"of {format_bytes(result.budget_bytes)} budget  [{bar}]",
        f"  Headroom: {result.headroom_percent:.1f}%   "
        f"Time: {result.wall_seconds:.2f}s   Result: {reason}",
    ]
    if passed:
        lines.append("  This app fits. Put the badge in your README:")
        lines.append("    fit4gb badge --peak "
                     f"{format_bytes(result.peak_bytes).replace(' ', '')} "
                     f"--budget {format_bytes(result.budget_bytes).replace(' ', '')} "
                     "-o fit4gb-badge.svg")
    return "\n".join(lines)


def cmd_check(args) -> int:
    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        print("fit4gb check: no command given. Example:\n"
              "  fit4gb check --budget 4GB -- python app.py",
              file=sys.stderr)
        return 2
    try:
        budget = parse_budget(args.budget)
    except ValueError as exc:
        print(f"fit4gb check: {exc}", file=sys.stderr)
        return 2
    try:
        result = run_check(command, budget, timeout=args.timeout,
                           kill_on_over=not args.no_kill)
    except FileNotFoundError:
        print(f"fit4gb check: command not found: {command[0]}",
              file=sys.stderr)
        return 2
    print(_report_card(result))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(result.to_dict(), fh, indent=2)
            fh.write("\n")
        print(f"  JSON report: {args.json}")
    if args.badge:
        with open(args.badge, "w", encoding="utf-8") as fh:
            fh.write(make_badge(result.peak_bytes, result.budget_bytes))
        print(f"  Badge: {args.badge}")
    return result.cli_exit_code


def cmd_badge(args) -> int:
    try:
        peak = parse_budget(args.peak)
        budget = parse_budget(args.budget)
    except ValueError as exc:
        print(f"fit4gb badge: {exc}", file=sys.stderr)
        return 2
    svg = make_badge(peak, budget)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(svg)
        print(f"Badge written: {args.output} "
              f"({format_bytes(peak)} / {format_bytes(budget)})")
    else:
        sys.stdout.write(svg)
    return 0


def cmd_doctor(args) -> int:
    result = scan(args.path)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(format_report(result))
    return 0


def cmd_info(args) -> int:
    info = machine_info()
    if args.json:
        print(json.dumps(info, indent=2))
        return 0
    print("Fit4GB — this machine")
    print(f"  OS    : {info['os']}")
    print(f"  CPU   : {info['cpu']} ({info['cpu_count']} cores)")
    print(f"  RAM   : {info['total_ram_human']}")
    print(f"  Python: {info['python']}")
    print("")
    print("  Which budgets make sense here?")
    for b in info["budgets"]:
        mark = "[ok]" if b["fits_this_machine"] else "[--]"
        print(f"    {mark} {b['budget']:>6}  {b['note']}")
    print("")
    print("  Reference machine for Fit4GB: a 13-year-old Fujitsu laptop,")
    print("  Intel i5-3230M, 4 GB RAM, Intel HD Graphics 4000, no GPU.")
    print("  If your app passes --budget 4GB, it runs there too.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fit4gb",
        description="Prove your AI app runs on a 4 GB laptop.")
    parser.add_argument("--version", action="version",
                        version=f"fit4gb {__version__}")
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p = sub.add_parser(
        "check", help="run a command and measure peak RAM of its "
                      "whole process tree against a budget")
    p.add_argument("--budget", default="4GB",
                   help="RAM budget, e.g. 512MB, 2GB, 4GiB (default 4GB)")
    p.add_argument("--timeout", type=float, default=None,
                   help="kill the command after this many seconds")
    p.add_argument("--json", metavar="FILE",
                   help="also write a JSON report to FILE")
    p.add_argument("--badge", metavar="FILE.svg",
                   help="also write an SVG badge to FILE")
    p.add_argument("--no-kill", action="store_true",
                   help="do not kill the command when it exceeds the "
                        "budget (default: kill, to protect a 4 GB laptop)")
    p.add_argument("command", nargs=argparse.REMAINDER,
                   help="command to run, after --")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("badge", help="generate a Fit4GB SVG badge")
    p.add_argument("--peak", required=True,
                   help="measured peak RAM, e.g. 1.8GB")
    p.add_argument("--budget", default="4GB", help="budget (default 4GB)")
    p.add_argument("-o", "--output", help="output .svg file "
                                          "(default: print to stdout)")
    p.set_defaults(func=cmd_badge)

    p = sub.add_parser(
        "doctor", help="static-scan a repo/folder for RAM risks "
                       "(Electron, Docker, torch, big model files...)")
    p.add_argument("path", nargs="?", default=".",
                   help="folder to scan (default: current folder)")
    p.add_argument("--json", action="store_true", help="JSON output")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("info", help="show this machine and which "
                                    "budgets make sense")
    p.add_argument("--json", action="store_true", help="JSON output")
    p.set_defaults(func=cmd_info)
    return parser


def main(argv=None) -> int:
    # Windows consoles often default to cp1252, which cannot encode the
    # check/cross marks in our report cards. Force UTF-8 with replacement
    # so output never crashes on an old laptop's terminal.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

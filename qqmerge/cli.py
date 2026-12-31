"""Command line interface for the small QQNT merge verifier."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from . import __version__
from .audit import audit_databases, render_markdown
from .merge import merge_ntmsg


def parse_cutoff(date_text: str | None, ts: int | None) -> int | None:
    """Return cutoff as local Unix seconds; date_text is YYYY-MM-DD at local 00:00."""
    if date_text and ts is not None:
        raise ValueError("use either --cutoff or --cutoff-ts, not both")
    if ts is not None:
        return int(ts)
    if not date_text:
        return None
    return int(datetime.strptime(date_text, "%Y-%m-%d").timestamp())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="qqmerge", description="QQNT reinstall merge helper and independent audit (plaintext nt_msg.db only).")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    m = sub.add_parser("merge", help="merge an old plaintext nt_msg.db into a target plaintext nt_msg.db")
    m.add_argument("--old", required=True, help="old plaintext nt_msg.db")
    m.add_argument("--target", required=True, help="target plaintext nt_msg.db (back it up first)")
    m.add_argument("--cutoff", help="keep old rows with 40050 <= local YYYY-MM-DD 00:00")
    m.add_argument("--cutoff-ts", type=int, help="cutoff as Unix seconds (overrides --cutoff semantics)")
    m.add_argument("--batch-size", type=int, default=25000, help="rows inserted per transaction (default 25000)")
    m.add_argument("--apply", action="store_true", help="actually modify target; without this only preview")
    m.add_argument("--json-out", help="write merge statistics as JSON")
    m.set_defaults(func=cmd_merge)

    a = sub.add_parser("audit", help="audit a plaintext nt_msg.db and optionally compare with old/before copies")
    a.add_argument("--merged", required=True, help="merged plaintext nt_msg.db")
    a.add_argument("--old", help="old plaintext nt_msg.db for row coverage attribution")
    a.add_argument("--before", help="pre-merge target copy to verify new-period preservation")
    a.add_argument("--cutoff", help="cutoff date for old coverage and preservation checks")
    a.add_argument("--cutoff-ts", type=int, help="cutoff as Unix seconds")
    a.add_argument("--quick", action="store_true", help="use quick_check instead of full integrity_check")
    a.add_argument("--json-out", help="write the audit as JSON")
    a.add_argument("--md-out", help="write the Markdown report to a file")
    a.set_defaults(func=cmd_audit)
    return parser


def cmd_merge(args) -> int:
    try:
        cutoff = parse_cutoff(args.cutoff, args.cutoff_ts)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        stats = merge_ntmsg(
            args.old,
            args.target,
            cutoff,
            apply=args.apply,
            batch_size=args.batch_size,
            progress=lambda line: print(line, file=sys.stderr, flush=True),
        )
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    if not args.apply:
        print("\n预览模式：没有修改目标库。备份并确认后加 --apply 才会真正写入。", file=sys.stderr)
    return 0


def _has_hard_issue(report: dict) -> bool:
    if not report["integrity"]["ok"]:
        return True
    if report["mapping"].get("unmapped_c2c_local_slots", 0):
        return True
    cov = report.get("old_coverage") or {}
    for key in ("c2c", "group"):
        item = cov.get(key)
        if item and (item.get("unexplained_absent", 0) or "error" in item):
            return True
    pres = report.get("preservation") or {}
    for item in (pres.get("tables") or {}).values():
        if not item.get("equal"):
            return True
    return False


def cmd_audit(args) -> int:
    try:
        cutoff = parse_cutoff(args.cutoff, args.cutoff_ts)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        report = audit_databases(args.merged, args.old, args.before, cutoff, full_integrity=not args.quick)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    md = render_markdown(report)
    print(md)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.md_out:
        Path(args.md_out).write_text(md, encoding="utf-8")
    return 2 if _has_hard_issue(report) else 0


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)

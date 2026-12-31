"""Field-adapted helper: merge files_in_chat/rich_media via the vendored upstream.

Usage:
    python examples/merge_aux.py old_export new_export 2026-11-07

Run this AFTER `python -m qqmerge merge --apply ...` has merged nt_msg.db.
It requires the pinned dependencies in vendor/ntqq-data-merge/requirements-lock.txt.
This helper is a record of the field workflow and is not covered by tests/test_merge_audit.py.
"""
from __future__ import annotations

import builtins
import datetime
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor" / "ntqq-data-merge"))


def main() -> int:
    if len(sys.argv) != 4:
        print(__doc__)
        return 2
    old_dir = Path(sys.argv[1]).resolve().as_posix().rstrip("/") + "/"
    new_dir = Path(sys.argv[2]).resolve().as_posix().rstrip("/") + "/"
    cutoff = int(datetime.datetime.strptime(sys.argv[3], "%Y-%m-%d").timestamp())

    import merge  # vendored upstream, Unlicense

    # Upstream asks Y/n for each insertion; this helper is explicitly an apply command.
    builtins.input = lambda _prompt="": "Y"
    mapping = merge.merge_uid_mapping(old_dir, new_dir)
    print(f"UID mapping entries: {len(mapping)}")
    merge.merge_files_in_chat(old_dir, new_dir, mapping, start_time=None, end_time=cutoff)
    merge.merge_rich_media(old_dir, new_dir, mapping, start_time=None, end_time=cutoff)
    print("Auxiliary merge finished. Re-run qqmerge audit before importing.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

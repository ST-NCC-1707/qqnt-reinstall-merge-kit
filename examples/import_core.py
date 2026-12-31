"""Field-adapted helper: encrypt merged core DBs back into the closed QQ nt_db.

Usage:
    set QQNT_KEY=...            (or you will be prompted without echo)
    python examples/import_core.py <active nt_db dir> <new_export/nt_db dir>

Only nt_msg.db, files_in_chat.db and rich_media.db are written.
FTS search DBs are intentionally NOT imported; QQ recreates an empty search index.
QQ must be completely closed; the script refuses if QQ.exe/QQEX.exe are visible.
"""
from __future__ import annotations

import getpass
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor" / "ntqq-data-merge"))
CORE_DBS = ("nt_msg.db", "files_in_chat.db", "rich_media.db")


def qq_processes() -> list[str]:
    try:
        out = subprocess.run(["tasklist", "/NH"], capture_output=True, text=True, errors="replace").stdout.lower()
    except OSError:
        return []
    return [name for name in ("qq.exe", "qqex.exe") if name in out]


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    active = Path(sys.argv[1]).resolve()
    export = Path(sys.argv[2]).resolve()
    if qq_processes():
        print("QQ.exe/QQEX.exe is still running; exit QQ completely first.", file=sys.stderr)
        return 2
    for name in CORE_DBS:
        if not (active / name).is_file() or not (export / name).is_file():
            print(f"missing {name} in active or export directory", file=sys.stderr)
            return 2
    key = os.environ.get("QQNT_KEY") or getpass.getpass("database key (hidden): ")
    from util import encrypt  # vendored upstream, Unlicense

    for name in CORE_DBS:
        print(f"encrypting {name} ...", flush=True)
        encrypt(str(active / name), str(export / name), key)
    print("Core import finished. '.backup.db' files were created beside the originals;")
    print("open QQ only after checking, and keep the backups until you are satisfied.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

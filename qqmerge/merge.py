"""Indexed, batched merge of an old plaintext nt_msg.db into a newer one.

Only plaintext SQLite copies should be passed to this module.  QQ itself must be
closed; encryption/decryption and key handling are deliberately out of scope.
The merge is restartable: rows already present by primary key, dedupe pair or
unique conversation key are skipped by INSERT OR IGNORE on a subsequent run.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Callable

from .constants import (
    LOCAL_SLOT_COL,
    RECENT_KEY,
    RECENT_TABLE,
    TABLE_SPECS,
    TIME_COL,
    UID_COLUMNS,
    UID_LOCAL,
    UID_NT,
    UID_TABLE,
    TableSpec,
)


class MergeError(RuntimeError):
    """Base error for a refused or failed merge."""


class SchemaMismatchError(MergeError):
    """The target is missing a table/column that the source needs."""


class UnmappedLocalSlotError(MergeError):
    """Old private-chat rows reference conversation slots missing from the mapping."""


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _connect_ro(path: Path) -> sqlite3.Connection:
    path = Path(path).resolve()
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)


def _table_names(conn: sqlite3.Connection, schema: str) -> set[str]:
    rows = conn.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type='table'").fetchall()
    return {r[0] for r in rows}


def _columns(conn: sqlite3.Connection, schema: str, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA {schema}.table_info({_q(table)})").fetchall()]


def _where_for(spec: TableSpec, cols: list[str], cutoff_ts: int | None) -> str:
    if spec.time_filtered and cutoff_ts is not None and TIME_COL in cols:
        return f" WHERE {_q(TIME_COL)} <= {int(cutoff_ts)}"
    return ""


def _build_mapping(src_rows, dst_rows):
    dst_by_nt: dict[object, int] = {}
    for local, nt, _nt2, _old in dst_rows:
        if nt in dst_by_nt and dst_by_nt[nt] != local:
            raise MergeError(f"target {UID_TABLE} contains duplicate {UID_NT}={nt!r}")
        dst_by_nt[nt] = local
    next_local = max((r[0] for r in dst_rows), default=0)
    mapping: dict[int, int] = {}
    new_rows: list[tuple[int, object, object, object]] = []
    for local, nt, nt2, old in src_rows:
        if nt is None:
            raise MergeError(f"source {UID_TABLE} contains NULL {UID_NT} for local slot {local}")
        if nt in dst_by_nt:
            mapping[local] = dst_by_nt[nt]
        else:
            next_local += 1
            dst_by_nt[nt] = next_local
            mapping[local] = next_local
            new_rows.append((next_local, nt, nt2, old))
    return mapping, new_rows


def preflight_merge(old_path, target_path, cutoff_ts: int | None = None) -> dict:
    """Validate inputs and compute the UID mapping without writing anything."""
    old_path = Path(old_path).resolve()
    target_path = Path(target_path).resolve()
    if not old_path.is_file():
        raise MergeError(f"old database not found: {old_path}")
    if not target_path.is_file():
        raise MergeError(f"target database not found: {target_path}")
    if old_path == target_path:
        raise MergeError("old database and target database are the same file")

    conn = _connect_ro(target_path)
    try:
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute("ATTACH DATABASE ? AS olddb", (str(old_path),))
        old_tables = _table_names(conn, "olddb")
        target_tables = _table_names(conn, "main")
        if UID_TABLE not in old_tables or UID_TABLE not in target_tables:
            raise SchemaMismatchError(f"{UID_TABLE} missing from old or target database")
        if RECENT_TABLE in old_tables and RECENT_TABLE not in target_tables:
            raise SchemaMismatchError(f"{RECENT_TABLE} exists in old database but not in target")

        uid_cols = ", ".join(_q(c) for c in UID_COLUMNS)
        src_map = conn.execute(f"SELECT {uid_cols} FROM olddb.{_q(UID_TABLE)}").fetchall()
        dst_map = conn.execute(f"SELECT {uid_cols} FROM main.{_q(UID_TABLE)}").fetchall()
        mapping, new_rows = _build_mapping(src_map, dst_map)

        conn.execute("CREATE TEMP TABLE uid_map (src INTEGER PRIMARY KEY, dst INTEGER NOT NULL)")
        conn.executemany("INSERT INTO temp.uid_map (src, dst) VALUES (?, ?)", list(mapping.items()))

        specs = []
        for spec in TABLE_SPECS:
            if spec.name not in old_tables:
                continue
            if spec.name not in target_tables:
                raise SchemaMismatchError(f"table {spec.name} exists in old database but not in target")
            s_cols = _columns(conn, "olddb", spec.name)
            t_cols = set(_columns(conn, "main", spec.name))
            missing = [c for c in s_cols if c not in t_cols]
            if missing:
                raise SchemaMismatchError(f"{spec.name}: target is missing source column(s): {', '.join(missing)}")
            where = _where_for(spec, s_cols, cutoff_ts)
            source_rows = conn.execute(f"SELECT COUNT(*) FROM olddb.{_q(spec.name)}{where}").fetchone()[0]
            target_rows = conn.execute(f"SELECT COUNT(*) FROM main.{_q(spec.name)}").fetchone()[0]
            if spec.remap_local_slot and LOCAL_SLOT_COL in s_cols:
                time_cond = f"{_q(TIME_COL)} <= {int(cutoff_ts)}" if (spec.time_filtered and cutoff_ts is not None and TIME_COL in s_cols) else "1=1"
                unmapped = conn.execute(
                    f"SELECT COUNT(*) FROM olddb.{_q(spec.name)} "
                    f"WHERE {time_cond} AND {_q(LOCAL_SLOT_COL)} NOT IN (SELECT src FROM temp.uid_map)"
                ).fetchone()[0]
                if unmapped:
                    raise UnmappedLocalSlotError(
                        f"{spec.name} has {unmapped} row(s) referencing conversation slots missing from "
                        f"{UID_TABLE}; merge refused before writing anything"
                    )
            specs.append({"spec": spec, "source_cols": s_cols, "source_rows": source_rows, "target_rows": target_rows})

        recent = None
        if RECENT_TABLE in old_tables:
            s_cols = _columns(conn, "olddb", RECENT_TABLE)
            t_cols = set(_columns(conn, "main", RECENT_TABLE))
            missing = [c for c in s_cols if c not in t_cols]
            if missing:
                raise SchemaMismatchError(f"{RECENT_TABLE}: target is missing source column(s): {', '.join(missing)}")
            if not all(k in s_cols for k in RECENT_KEY):
                raise SchemaMismatchError(f"{RECENT_TABLE}: expected key columns {RECENT_KEY} not found")
            same = f"m.{_q(RECENT_KEY[0])} = r.{_q(RECENT_KEY[0])} AND m.{_q(RECENT_KEY[1])} = r.{_q(RECENT_KEY[1])}"
            old_only = conn.execute(
                f"SELECT COUNT(*) FROM olddb.{_q(RECENT_TABLE)} r WHERE NOT EXISTS "
                f"(SELECT 1 FROM main.{_q(RECENT_TABLE)} m WHERE {same})"
            ).fetchone()[0]
            recent = {"source_cols": s_cols, "old_only": old_only}

        return {
            "mapping": mapping,
            "new_rows": new_rows,
            "uid_source_rows": len(src_map),
            "uid_target_before": len(dst_map),
            "specs": specs,
            "recent": recent,
            "old_path": str(old_path),
            "target_path": str(target_path),
            "cutoff_ts": cutoff_ts,
        }
    finally:
        conn.close()


def _merge_table(
    conn: sqlite3.Connection,
    spec: TableSpec,
    s_cols: list[str],
    cutoff_ts: int | None,
    batch_size: int,
    emit: Callable[[str], None],
) -> dict:
    table = _q(spec.name)
    select_cols = ", ".join(_q(c) for c in s_cols)
    where = _where_for(spec, s_cols, cutoff_ts)
    conn.execute("DROP TABLE IF EXISTS temp.cand")
    conn.execute(f"CREATE TEMP TABLE cand AS SELECT {select_cols} FROM olddb.{table}{where}")
    candidates = conn.execute("SELECT COUNT(*) FROM temp.cand").fetchone()[0]

    if spec.remap_local_slot and LOCAL_SLOT_COL in s_cols:
        conn.execute(
            f"UPDATE temp.cand SET {_q(LOCAL_SLOT_COL)} = "
            f"(SELECT dst FROM temp.uid_map m WHERE m.src = temp.cand.{_q(LOCAL_SLOT_COL)}) "
            f"WHERE {_q(LOCAL_SLOT_COL)} IN (SELECT src FROM temp.uid_map)"
        )
        left = conn.execute(
            f"SELECT COUNT(*) FROM temp.cand WHERE {_q(LOCAL_SLOT_COL)} NOT IN (SELECT dst FROM temp.uid_map)"
        ).fetchone()[0]
        if left:
            raise UnmappedLocalSlotError(f"{spec.name}: {left} unmapped local slot(s) remain after remap")

    pair_removed = 0
    if spec.dedupe_pair:
        a, b = spec.dedupe_pair
        idx = _q(f"_qqmerge_tmp_{spec.name}_pair")
        conn.execute(f"CREATE INDEX IF NOT EXISTS main.{idx} ON {table} ({_q(a)}, {_q(b)})")
        try:
            before = conn.execute("SELECT COUNT(*) FROM temp.cand").fetchone()[0]
            conn.execute(
                f"DELETE FROM temp.cand WHERE EXISTS (SELECT 1 FROM main.{table} m "
                f"WHERE m.{_q(a)} = temp.cand.{_q(a)} AND m.{_q(b)} = temp.cand.{_q(b)})"
            )
            pair_removed = before - conn.execute("SELECT COUNT(*) FROM temp.cand").fetchone()[0]
        finally:
            conn.execute(f"DROP INDEX IF EXISTS main.{idx}")

    pk_removed = 0
    if spec.pk in s_cols:
        before = conn.execute("SELECT COUNT(*) FROM temp.cand").fetchone()[0]
        conn.execute(
            f"DELETE FROM temp.cand WHERE EXISTS (SELECT 1 FROM main.{table} m "
            f"WHERE m.{_q(spec.pk)} = temp.cand.{_q(spec.pk)})"
        )
        pk_removed = before - conn.execute("SELECT COUNT(*) FROM temp.cand").fetchone()[0]

    to_insert = conn.execute("SELECT COUNT(*) FROM temp.cand").fetchone()[0]
    inserted = 0
    batch_no = 0
    remaining = to_insert
    while remaining > 0:
        batch_no += 1
        conn.execute("BEGIN")
        try:
            before = conn.total_changes
            conn.execute(
                f"INSERT OR IGNORE INTO main.{table} ({select_cols}) "
                f"SELECT {select_cols} FROM temp.cand LIMIT {int(batch_size)}"
            )
            gained = conn.total_changes - before
            conn.execute(
                f"DELETE FROM temp.cand WHERE rowid IN (SELECT rowid FROM temp.cand LIMIT {int(batch_size)})"
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        inserted += gained
        remaining = conn.execute("SELECT COUNT(*) FROM temp.cand").fetchone()[0]
        emit(f"  {spec.name}: batch {batch_no}, inserted {gained}, inserted total {inserted}, remaining {remaining}")

    conn.execute("DROP TABLE IF EXISTS temp.cand")
    final_rows = conn.execute(f"SELECT COUNT(*) FROM main.{table}").fetchone()[0]
    return {
        "candidates": candidates,
        "skipped_existing_pair": pair_removed,
        "skipped_existing_pk": pk_removed,
        "inserted": inserted,
        "skipped_by_constraint": to_insert - inserted,
        "target_rows_before": final_rows - inserted,
        "target_rows_after": final_rows,
    }


def _merge_recent(conn: sqlite3.Connection, recent: dict) -> dict:
    table = _q(RECENT_TABLE)
    s_cols = recent["source_cols"]
    select_cols = ", ".join(_q(c) for c in s_cols)
    same = f"m.{_q(RECENT_KEY[0])} = r.{_q(RECENT_KEY[0])} AND m.{_q(RECENT_KEY[1])} = r.{_q(RECENT_KEY[1])}"
    conn.execute("DROP TABLE IF EXISTS temp.cand_recent")
    conn.execute(
        f"CREATE TEMP TABLE cand_recent AS SELECT {select_cols} FROM olddb.{table} r WHERE NOT EXISTS "
        f"(SELECT 1 FROM main.{table} m WHERE {same})"
    )
    candidates = conn.execute("SELECT COUNT(*) FROM temp.cand_recent").fetchone()[0]
    before_rows = conn.execute(f"SELECT COUNT(*) FROM main.{table}").fetchone()[0]
    conn.execute("BEGIN")
    try:
        before = conn.total_changes
        conn.execute(
            f"INSERT OR IGNORE INTO main.{table} ({select_cols}) SELECT {select_cols} FROM temp.cand_recent"
        )
        inserted = conn.total_changes - before
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    conn.execute("DROP TABLE IF EXISTS temp.cand_recent")
    after_rows = conn.execute(f"SELECT COUNT(*) FROM main.{table}").fetchone()[0]
    return {"old_only_candidates": candidates, "inserted": inserted, "target_rows_before": before_rows, "target_rows_after": after_rows}


def merge_ntmsg(
    old_path,
    target_path,
    cutoff_ts: int | None = None,
    *,
    apply: bool = False,
    batch_size: int = 25000,
    progress: Callable[[str], None] | None = None,
) -> dict:
    """Merge old plaintext nt_msg.db into target plaintext nt_msg.db.

    Without apply=True the target is never opened for writing; a preview is returned.
    """
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")
    pre = preflight_merge(old_path, target_path, cutoff_ts)
    mapping = pre["mapping"]
    emit = progress or (lambda _msg: None)
    stats: dict = {
        "applied": False,
        "old_path": pre["old_path"],
        "target_path": pre["target_path"],
        "cutoff_ts": cutoff_ts,
        "batch_size": batch_size,
        "uid_mapping": {
            "source_rows": pre["uid_source_rows"],
            "target_before": pre["uid_target_before"],
            "matched": len(mapping) - len(pre["new_rows"]),
            "added": len(pre["new_rows"]),
            "target_after": pre["uid_target_before"] + len(pre["new_rows"]),
        },
        "tables": {},
        "recent_contact_v3_table": None,
    }
    if pre["recent"]:
        stats["recent_contact_v3_table"] = {"old_only_candidates": pre["recent"]["old_only"]}
    if not apply:
        for item in pre["specs"]:
            spec = item["spec"]
            stats["tables"][spec.name] = {
                "source_rows_after_cutoff": item["source_rows"],
                "target_rows_before": item["target_rows"],
            }
        return stats

    target_path = Path(target_path)
    conn = sqlite3.connect(str(target_path), timeout=60, isolation_level=None)
    try:
        conn.execute("PRAGMA main.cache_size=-200000")
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute("PRAGMA foreign_keys=OFF")
        before_check = conn.execute("PRAGMA main.quick_check(1)").fetchone()
        if not before_check or before_check[0] != "ok":
            raise MergeError(f"target failed pre-merge quick_check: {before_check!r}")
        conn.execute("PRAGMA main.journal_mode=WAL")
        conn.execute("PRAGMA main.synchronous=NORMAL")
        conn.execute("ATTACH DATABASE ? AS olddb", (str(Path(old_path).resolve()),))

        # 1) merge UID mapping
        cols = ", ".join(_q(c) for c in UID_COLUMNS)
        conn.execute("BEGIN IMMEDIATE")
        try:
            if pre["new_rows"]:
                conn.executemany(
                    f"INSERT INTO main.{_q(UID_TABLE)} ({cols}) VALUES (?, ?, ?, ?)",
                    pre["new_rows"],
                )
            if conn.execute("SELECT 1 FROM main.sqlite_master WHERE type='table' AND name='sqlite_sequence'").fetchone():
                conn.execute(
                    f"UPDATE main.sqlite_sequence SET seq = (SELECT MAX({_q(UID_LOCAL)}) FROM main.{_q(UID_TABLE)}) "
                    f"WHERE name = ?",
                    (UID_TABLE,),
                )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        emit(f"UID mapping: matched {stats['uid_mapping']['matched']}, added {len(pre['new_rows'])}")

        conn.execute("CREATE TEMP TABLE uid_map (src INTEGER PRIMARY KEY, dst INTEGER NOT NULL)")
        conn.executemany("INSERT INTO temp.uid_map (src, dst) VALUES (?, ?)", list(mapping.items()))

        # 2) merge message tables
        for item in pre["specs"]:
            spec = item["spec"]
            emit(f"merging {spec.name} ...")
            stats["tables"][spec.name] = _merge_table(conn, spec, item["source_cols"], cutoff_ts, batch_size, emit)

        # 3) merge chat-list entries that only exist in the old database
        if pre["recent"]:
            stats["recent_contact_v3_table"] = _merge_recent(conn, pre["recent"])

        after_check = conn.execute("PRAGMA main.quick_check(1)").fetchone()
        if not after_check or after_check[0] != "ok":
            raise MergeError(f"target failed post-merge quick_check: {after_check!r}")
        conn.execute("PRAGMA main.wal_checkpoint(TRUNCATE)")
        conn.execute("PRAGMA main.journal_mode=DELETE")
        stats["applied"] = True
        stats["post_merge_quick_check"] = after_check[0]
        return stats
    finally:
        conn.close()

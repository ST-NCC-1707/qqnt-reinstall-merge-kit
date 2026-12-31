"""Independent, read-only audit for merged QQNT nt_msg.db copies."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from .constants import LOCAL_SLOT_COL, RECENT_KEY, RECENT_TABLE, TABLE_SPECS, TIME_COL, UID_TABLE
from .merge import _connect_ro, _q, _table_names


def _fmt_ts(value):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value).strftime("%Y-%m-%d %H:%M:%S")
    return None


def _cols(conn, schema, table):
    return [r[1] for r in conn.execute(f"PRAGMA {schema}.table_info({_q(table)})").fetchall()]


def _count(conn, schema, table):
    return conn.execute(f"SELECT COUNT(*) FROM {schema}.{_q(table)}").fetchone()[0]


def _dup_stats(conn, table):
    row = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(c - 1), 0) FROM ("
        "SELECT COUNT(*) AS c FROM main." + _q(table) + " GROUP BY \"40002\", \"40050\" HAVING c > 1)"
    ).fetchone()
    return {"duplicate_groups": row[0], "extra_rows": row[1]}


def _attach_ro(conn, alias, path):
    conn.execute(f"ATTACH DATABASE ? AS {alias}", (str(Path(path).resolve()),))


def _old_time_cond(alias, cols, cutoff_ts):
    if cutoff_ts is not None and TIME_COL in cols:
        return f"{alias}.{_q(TIME_COL)} <= {int(cutoff_ts)}"
    return "1=1"


def _prepare_pairs(conn, table, temp_name):
    conn.execute(f"DROP TABLE IF EXISTS temp.{_q(temp_name)}")
    conn.execute(
        "CREATE TEMP TABLE " + _q(temp_name) + " AS SELECT \"40002\" AS a, \"40050\" AS b FROM main." + _q(table)
    )
    conn.execute("CREATE INDEX " + _q(temp_name + "_idx") + " ON " + _q(temp_name) + "(a, b)")


def _coverage_for_table(conn, old_table, pairs_name, c2c, cutoff_ts):
    old_cols = _cols(conn, "olddb", old_table)
    time_cond = _old_time_cond("o", old_cols, cutoff_ts)
    conn.execute("DROP TABLE IF EXISTS temp.old_scope")
    if c2c:
        if "40005" not in old_cols:
            return {"error": "old c2c table has no 40005 column; cannot check unique-key duplicates"}
        conn.execute(
            "CREATE TEMP TABLE old_scope AS SELECT o.\"40001\" AS pk, o.\"40002\" AS rand, "
            "o.\"40050\" AS t, o.\"40005\" AS seq, o.\"40027\" AS slot, mo.newlocal AS newlocal "
            "FROM olddb." + _q(old_table) + " o LEFT JOIN temp.map_old mo ON mo.oldlocal = o.\"40027\" "
            "WHERE " + time_cond
        )
        uk_join = "m.\"40027\" = o.newlocal AND m.\"40002\" = o.rand AND m.\"40005\" = o.seq"
    else:
        conn.execute(
            "CREATE TEMP TABLE old_scope AS SELECT o.\"40001\" AS pk, o.\"40002\" AS rand, "
            "o.\"40050\" AS t, o.\"40003\" AS seq, o.\"40027\" AS slot "
            "FROM olddb." + _q(old_table) + " o WHERE " + time_cond
        )
        uk_join = "m.\"40027\" = o.slot AND m.\"40003\" = o.seq AND m.\"40002\" = o.rand"
    target = _q(old_table)
    absent = "NOT EXISTS (SELECT 1 FROM main." + target + " m WHERE m.\"40001\" = o.pk)"
    pair_exists = "EXISTS (SELECT 1 FROM temp." + _q(pairs_name) + " p WHERE p.a = o.rand AND p.b = o.t)"
    uk_exists = "EXISTS (SELECT 1 FROM main." + target + " m WHERE " + uk_join + ")"
    total = conn.execute("SELECT COUNT(*) FROM temp.old_scope").fetchone()[0]
    present = conn.execute(
        "SELECT COUNT(*) FROM temp.old_scope o WHERE EXISTS (SELECT 1 FROM main." + target + " m WHERE m.\"40001\" = o.pk)"
    ).fetchone()[0]
    pair_n = conn.execute("SELECT COUNT(*) FROM temp.old_scope o WHERE " + absent + " AND " + pair_exists).fetchone()[0]
    uk_n = conn.execute(
        "SELECT COUNT(*) FROM temp.old_scope o WHERE " + absent + " AND NOT " + pair_exists + " AND " + uk_exists
    ).fetchone()[0]
    unexplained = conn.execute(
        "SELECT COUNT(*) FROM temp.old_scope o WHERE " + absent + " AND NOT " + pair_exists + " AND NOT " + uk_exists
    ).fetchone()[0]
    return {
        "old_rows_in_scope": total,
        "present_by_pk": present,
        "absent_by_pk": total - present,
        "absent_explained_by_same_random_time": pair_n,
        "absent_explained_by_unique_conversation_key": uk_n,
        "unexplained_absent": unexplained,
        "cutoff_filter_applied": bool(cutoff_ts is not None and TIME_COL in old_cols),
    }


def audit_databases(merged_path, old_path=None, before_path=None, cutoff_ts=None, *, full_integrity=True):
    """Audit a merged plaintext nt_msg.db without modifying it."""
    merged_path = Path(merged_path).resolve()
    if not merged_path.is_file():
        raise FileNotFoundError(f"merged database not found: {merged_path}")
    if old_path is not None and Path(old_path).resolve() == merged_path:
        raise ValueError("old database and merged database are the same file")
    if before_path is not None and Path(before_path).resolve() == merged_path:
        raise ValueError("before database and merged database are the same file")

    conn = _connect_ro(merged_path)
    try:
        mode = "integrity_check" if full_integrity else "quick_check"
        integrity_rows = [r[0] for r in conn.execute(f"PRAGMA {mode}(1)").fetchall()]
        report = {
            "meta": {
                "merged": str(merged_path),
                "old": str(Path(old_path).resolve()) if old_path else None,
                "before": str(Path(before_path).resolve()) if before_path else None,
                "cutoff_ts": cutoff_ts,
                "integrity_mode": mode,
            },
            "integrity": {"mode": mode, "result": integrity_rows, "ok": integrity_rows == ["ok"]},
            "counts": {},
            "duplicate_pairs": {},
            "mapping": {},
            "old_coverage": None,
            "baseline": None,
            "preservation": None,
        }
        tables = _table_names(conn, "main")

        for spec in TABLE_SPECS:
            if spec.name not in tables:
                continue
            entry = {"rows": _count(conn, "main", spec.name)}
            cols = _cols(conn, "main", spec.name)
            if TIME_COL in cols:
                mn, mx = conn.execute(
                    "SELECT MIN(" + _q(TIME_COL) + "), MAX(" + _q(TIME_COL) + ") FROM main." + _q(spec.name)
                ).fetchone()
                entry.update({"min_time": mn, "max_time": mx, "min_time_text": _fmt_ts(mn), "max_time_text": _fmt_ts(mx)})
            report["counts"][spec.name] = entry
        if RECENT_TABLE in tables:
            report["counts"][RECENT_TABLE] = {"rows": _count(conn, "main", RECENT_TABLE)}

        for table in ("c2c_msg_table", "group_msg_table"):
            if table in tables:
                report["duplicate_pairs"][table] = _dup_stats(conn, table)

        if UID_TABLE in tables:
            total, distinct_uid, max_local = conn.execute(
                'SELECT COUNT(*), COUNT(DISTINCT "48902"), MAX("48901") FROM main.' + _q(UID_TABLE)
            ).fetchone()
            nulls = conn.execute(
                'SELECT COUNT(*) FROM main.' + _q(UID_TABLE) + ' WHERE "48902" IS NULL OR "48902" = ?', ("",)
            ).fetchone()[0]
            mapping = {
                "rows": total,
                "distinct_nt_uid": distinct_uid,
                "max_local": max_local,
                "duplicate_or_extra_uid_rows": total - distinct_uid,
                "null_uid_rows": nulls,
            }
            if "c2c_msg_table" in tables:
                mapping["unmapped_c2c_local_slots"] = conn.execute(
                    'SELECT COUNT(*) FROM main.c2c_msg_table m WHERE NOT EXISTS '
                    '(SELECT 1 FROM main.' + _q(UID_TABLE) + ' u WHERE u."48901" = m."40027")'
                ).fetchone()[0]
            report["mapping"] = mapping

        if old_path is not None:
            old_path = Path(old_path).resolve()
            if not old_path.is_file():
                raise FileNotFoundError(f"old database not found: {old_path}")
            _attach_ro(conn, "olddb", old_path)
            old_tables = _table_names(conn, "olddb")
            coverage = {
                "map_old_rows": 0,
                "map_old_unmatched": 0,
                "c2c": None,
                "group": None,
                "recent_contact_old_only": None,
                "cutoff_ts": cutoff_ts,
            }
            if UID_TABLE in old_tables and UID_TABLE in tables:
                conn.execute("DROP TABLE IF EXISTS temp.map_old")
                conn.execute(
                    'CREATE TEMP TABLE map_old AS SELECT om."48901" AS oldlocal, nm."48901" AS newlocal, '
                    'CASE WHEN nm."48901" IS NULL THEN 0 ELSE 1 END AS matched '
                    "FROM olddb." + _q(UID_TABLE) + ' om LEFT JOIN main.' + _q(UID_TABLE) + ' nm '
                    'ON nm."48902" = om."48902"'
                )
                row = conn.execute(
                    "SELECT COUNT(*), COALESCE(SUM(CASE WHEN matched = 0 THEN 1 ELSE 0 END), 0) FROM temp.map_old"
                ).fetchone()
                coverage["map_old_rows"], coverage["map_old_unmatched"] = row[0], row[1]

            if "c2c_msg_table" in old_tables and "c2c_msg_table" in tables and UID_TABLE in old_tables and UID_TABLE in tables:
                _prepare_pairs(conn, "c2c_msg_table", "target_pairs_c2c")
                coverage["c2c"] = _coverage_for_table(conn, "c2c_msg_table", "target_pairs_c2c", True, cutoff_ts)
            if "group_msg_table" in old_tables and "group_msg_table" in tables:
                _prepare_pairs(conn, "group_msg_table", "target_pairs_group")
                coverage["group"] = _coverage_for_table(conn, "group_msg_table", "target_pairs_group", False, cutoff_ts)
            if RECENT_TABLE in old_tables and RECENT_TABLE in tables:
                old_cols = _cols(conn, "olddb", RECENT_TABLE)
                if all(k in old_cols for k in RECENT_KEY):
                    same = (
                        "m." + _q(RECENT_KEY[0]) + " = r." + _q(RECENT_KEY[0]) + " AND "
                        "m." + _q(RECENT_KEY[1]) + " = r." + _q(RECENT_KEY[1])
                    )
                    coverage["recent_contact_old_only"] = conn.execute(
                        "SELECT COUNT(*) FROM olddb." + _q(RECENT_TABLE) + " r WHERE NOT EXISTS "
                        "(SELECT 1 FROM main." + _q(RECENT_TABLE) + " m WHERE " + same + ")"
                    ).fetchone()[0]
            report["old_coverage"] = coverage

        if before_path is not None:
            before_path = Path(before_path).resolve()
            if not before_path.is_file():
                raise FileNotFoundError(f"baseline database not found: {before_path}")
            _attach_ro(conn, "beforedb", before_path)
            before_tables = _table_names(conn, "beforedb")
            baseline = {}
            for table in [spec.name for spec in TABLE_SPECS] + [RECENT_TABLE]:
                if table in before_tables:
                    baseline[table] = _count(conn, "beforedb", table)
            report["baseline"] = {"counts": baseline}
            if cutoff_ts is not None:
                preservation = {}
                for table in ("c2c_msg_table", "group_msg_table"):
                    if table not in before_tables or table not in tables:
                        continue
                    name = _q(table)
                    b_total = conn.execute(
                        "SELECT COUNT(*) FROM beforedb." + name + " WHERE " + _q(TIME_COL) + " >= " + str(int(cutoff_ts))
                    ).fetchone()[0]
                    m_total = conn.execute(
                        "SELECT COUNT(*) FROM main." + name + " WHERE " + _q(TIME_COL) + " >= " + str(int(cutoff_ts))
                    ).fetchone()[0]
                    q = (
                        "SELECT date(" + _q(TIME_COL) + ", 'unixepoch', 'localtime') AS d, COUNT(*) "
                        "FROM {schema}." + name + " WHERE " + _q(TIME_COL) + " >= " + str(int(cutoff_ts)) + " GROUP BY d"
                    )
                    b_days = dict(conn.execute(q.format(schema="beforedb")).fetchall())
                    m_days = dict(conn.execute(q.format(schema="main")).fetchall())
                    differing = [
                        {"date": d, "before": b_days.get(d, 0), "merged": m_days.get(d, 0)}
                        for d in sorted(set(b_days) | set(m_days))
                        if b_days.get(d, 0) != m_days.get(d, 0)
                    ]
                    preservation[table] = {
                        "before_rows_since_cutoff": b_total,
                        "merged_rows_since_cutoff": m_total,
                        "equal": b_total == m_total and not differing,
                        "differing_days": differing,
                    }
                report["preservation"] = {"cutoff_ts": cutoff_ts, "tables": preservation}
        return report
    finally:
        conn.close()


def render_markdown(report):
    """Render an audit report as compact Chinese Markdown."""
    lines = ["# QQNT 合并校验报告", ""]
    integrity = report["integrity"]
    lines.append("- 完整性检查（" + integrity["mode"] + "）：**" + ("ok" if integrity["ok"] else "FAILED") + "** — " + str(integrity["result"]))
    meta = report["meta"]
    if meta.get("cutoff_ts") is not None:
        lines.append("- 合并截止时间：" + str(meta["cutoff_ts"]) + "（" + str(_fmt_ts(meta["cutoff_ts"])) + "，本机时区）")
    lines += ["", "## 表行数", "", "| 表 | 行数 | 时间范围 |", "|---|---:|---|"]
    for name, entry in report["counts"].items():
        rng = ""
        if "min_time_text" in entry:
            rng = f"{entry['min_time_text']} ～ {entry['max_time_text']}"
        lines.append(f"| {name} | {entry['rows']:,} | {rng} |")

    lines += ["", "## 重复与映射", ""]
    for table, dup in report["duplicate_pairs"].items():
        lines.append(f"- {table} 同 (msgRandom, msgTime) 重复：{dup['duplicate_groups']:,} 组，多出的行 {dup['extra_rows']:,}")
    m = report.get("mapping") or {}
    if m:
        lines.append(
            f"- UID 映射：{m['rows']:,} 行，去重 UID {m['distinct_nt_uid']:,} 个，最大 local id {m['max_local']}，"
            f"重复/额外 UID 行 {m['duplicate_or_extra_uid_rows']:,}，空 UID {m['null_uid_rows']:,}"
        )
        if "unmapped_c2c_local_slots" in m:
            lines.append(f"- 未映射的私聊会话槽：{m['unmapped_c2c_local_slots']:,} 行")
    lines.append("- 说明：按 (msgRandom, msgTime) 的重复可能来自系统提示（例如 random=0）；判断消息是否完整应同时看同会话唯一键与旧行追溯结果。")

    cov = report.get("old_coverage")
    if cov:
        lines += ["", "## 旧行追溯", ""]
        lines.append(f"- 旧 UID 映射：{cov['map_old_rows']:,} 行，未匹配 {cov['map_old_unmatched']:,}")
        for key, label in (("c2c", "私聊 c2c"), ("group", "群聊 group")):
            item = cov.get(key)
            if not item:
                continue
            if "error" in item:
                lines.append(f"- {label}：{item['error']}")
                continue
            lines.append(
                f"- {label}：旧行 {item['old_rows_in_scope']:,}；按主键已在合并库 {item['present_by_pk']:,}；"
                f"按主键不在 {item['absent_by_pk']:,}，其中同随机数/时间重复 {item['absent_explained_by_same_random_time']:,}、"
                f"同会话唯一键重复 {item['absent_explained_by_unique_conversation_key']:,}、**无法解释 {item['unexplained_absent']:,}**"
            )
        if cov.get("recent_contact_old_only") is not None:
            lines.append(f"- 仅旧库存在的会话入口：{cov['recent_contact_old_only']:,}")

    base = report.get("baseline")
    if base:
        lines += ["", "## 合并前基线", ""]
        for name, value in base["counts"].items():
            now = report["counts"].get(name, {}).get("rows")
            lines.append(f"- {name}：合并前 {value:,} → 合并后 {now if now is not None else '缺失'}")
    pres = report.get("preservation")
    if pres:
        lines += ["", "## 截止时间之后的新消息守恒", "", "| 表 | 合并前行数 | 合并后行数 | 一致 |", "|---|---:|---:|---|"]
        for table, item in pres["tables"].items():
            lines.append(f"| {table} | {item['before_rows_since_cutoff']:,} | {item['merged_rows_since_cutoff']:,} | {'是' if item['equal'] else '否'} |")
        for table, item in pres["tables"].items():
            if item["differing_days"]:
                lines.append(f"- {table} 不一致日期：" + "，".join(f"{d['date']}（{d['before']}→{d['merged']}）" for d in item["differing_days"][:20]))
    lines += ["", "> 本报告只校验消息库的结构、计数和追溯关系；不解密、不验证界面显示、不验证搜索索引。"]
    return "\n".join(lines) + "\n"

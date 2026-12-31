"""Synthetic, privacy-free tests for qqmerge.merge and qqmerge.audit."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from qqmerge.audit import audit_databases, render_markdown
from qqmerge.merge import UnmappedLocalSlotError, merge_ntmsg


def ts(text):
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").timestamp())


def C(*names):
    return ", ".join('"' + n + '"' for n in names)


CUTOFF = int(datetime(2026, 11, 7).timestamp())


def insert(conn, table, cols, rows):
    sql = f"INSERT INTO {table} ({C(*cols)}) VALUES ({', '.join('?' for _ in cols)})"
    conn.executemany(sql, rows)


def create_schema(conn, extra_column=False):
    extra = f", {C('40722')} INTEGER" if extra_column else ""
    c2c = C("40001", "40002", "40003", "40005", "40027", "40050", "40020")
    grp = C("40001", "40002", "40003", "40027", "40050", "40020")
    at = C("40001", "40027", "40020", "40100", "40050", "40003")
    data = C("40001", "40002", "40003", "40005", "40027", "40050", "40020")
    pai = C("48901")
    pai2 = C("48902")
    uid = C("48901", "48902", "48912", "1002")
    recent = C("40055", "40021", "40020", "40050")
    conn.executescript(
        f"""
        CREATE TABLE c2c_msg_table ({c2c}{extra});
        CREATE TABLE group_msg_table ({grp}{extra});
        CREATE TABLE group_at_me_msg ({at});
        CREATE TABLE dataline_msg_table ({data}{extra});
        CREATE TABLE discuss_msg_table ({data}{extra});
        CREATE TABLE pai_yi_pai_msg_id_table ({pai} TEXT PRIMARY KEY, {pai2} BLOB);
        CREATE TABLE nt_uid_mapping_table ({uid.split(', ')[0]} INTEGER PRIMARY KEY AUTOINCREMENT, {C('48902')} TEXT, {C('48912')} TEXT, {C('1002')} INTEGER);
        CREATE TABLE recent_contact_v3_table ({recent});
        """
    )
    # The numeric PK columns need their declared types; SQLite accepts untyped PKs,
    # but keeping the explicit declaration makes the fixture closer to the real schema.
    if extra_column:
        conn.execute("CREATE UNIQUE INDEX c2c_u ON c2c_msg_table(" + C("40027", "40002", "40005") + ")")
        conn.execute("CREATE UNIQUE INDEX group_u ON group_msg_table(" + C("40027", "40003", "40002") + ")")
        conn.execute("CREATE UNIQUE INDEX dataline_u ON dataline_msg_table(" + C("40027", "40002", "40005") + ")")
        conn.execute("CREATE UNIQUE INDEX discuss_u ON discuss_msg_table(" + C("40027", "40002", "40005") + ")")
        conn.execute("CREATE UNIQUE INDEX recent_u ON recent_contact_v3_table(" + C("40055", "40021") + ")")


def build_fixture(root: Path):
    old = root / "old.db"
    before = root / "new_before.db"
    c_old = sqlite3.connect(old)
    create_schema(c_old, extra_column=False)
    insert(c_old, "nt_uid_mapping_table", ["48901", "48902", "48912", "1002"],
           [(1, "u1", "u1_2", 101), (2, "u2", "u2_2", 102), (3, "u3", "u3_2", 103), (4, "u4", "u4_2", 104)])
    insert(c_old, "c2c_msg_table", ["40001", "40002", "40003", "40005", "40027", "40050", "40020"], [
        (100, 500, 1, 1, 1, ts("2026-11-04 10:00"), "target existing"),
        (201, 501, 1, 8, 1, ts("2026-11-05 09:00"), "old pair duplicate"),
        (202, 502, 1, 1, 2, ts("2026-11-06 10:01"), "old unique-key duplicate"),
        (203, 503, 1, 2, 2, ts("2026-11-06 11:00"), "old private restored via slot 2->5"),
        (204, 504, 1, 1, 3, ts("2026-11-06 12:00"), "old private restored via new slot 3->7"),
        (205, 505, 1, 1, 4, ts("2026-11-08 10:00"), "old after cutoff must be ignored"),
    ])
    insert(c_old, "group_msg_table", ["40001", "40002", "40003", "40027", "40050", "40020"], [
        (1000, 700, 1, 9001, ts("2026-11-06 09:00"), "group target existing"),
        (2001, 701, 2, 9001, ts("2026-11-06 10:05"), "old unique key duplicate"),
        (2002, 703, 1, 9003, ts("2026-11-06 11:00"), "old group restored"),
        (2003, 704, 1, 9003, ts("2026-11-08 10:00"), "old group after cutoff"),
    ])
    insert(c_old, "group_at_me_msg", ["40001", "40027", "40020", "40100", "40050", "40003"], [
        (10, 9001, "dup pk", 1, ts("2026-11-06 10:00"), 0),
        (13, 9001, "old at restored", 2, ts("2026-11-06 11:00"), 3),
        (14, 9001, "old at after cutoff", 3, ts("2026-11-08 10:00"), 4),
    ])
    insert(c_old, "dataline_msg_table", ["40001", "40002", "40003", "40005", "40027", "40050", "40020"], [
        (2, 801, 1, 1, 2, ts("2026-11-06 10:00"), "old data line"),
        (3, 802, 1, 1, 2, ts("2026-11-08 10:00"), "after cutoff"),
    ])
    insert(c_old, "pai_yi_pai_msg_id_table", ["48901", "48902"], [("k1", b"x"), ("k3", b"z")])
    insert(c_old, "recent_contact_v3_table", ["40055", "40021", "40020", "40050"], [
        (1, "u1", "old duplicate", ts("2026-11-04 10:00")),
        (2, "g9001", "old-only group", ts("2026-11-06 10:00")),
        (1, "u3", "old-only private", ts("2026-11-06 10:00")),
        (1, "u4", "old-only private 2", ts("2026-11-06 10:00")),
    ])
    c_old.commit(); c_old.close()

    c_before = sqlite3.connect(before)
    create_schema(c_before, extra_column=True)
    insert(c_before, "nt_uid_mapping_table", ["48901", "48902", "48912", "1002"],
           [(1, "u1", "u1_2", 101), (5, "u2", "u2_2", 102), (6, "u6", "u6_2", 106)])
    insert(c_before, "c2c_msg_table", ["40001", "40002", "40003", "40005", "40027", "40050", "40020", "40722"], [
        (100, 500, 1, 1, 1, ts("2026-11-04 10:00"), "target existing", 11),
        (101, 501, 1, 9, 1, ts("2026-11-05 09:00"), "target pair dupe", 12),
        (102, 502, 1, 1, 5, ts("2026-11-06 10:00"), "target unique key holder", 13),
        (103, 600, 1, 1, 5, ts("2026-11-07 10:00"), "new private after cutoff", 14),
    ])
    insert(c_before, "group_msg_table", ["40001", "40002", "40003", "40027", "40050", "40020", "40722"], [
        (1000, 700, 1, 9001, ts("2026-11-06 09:00"), "group target existing", 21),
        (1001, 701, 2, 9001, ts("2026-11-06 10:00"), "group target unique key holder", 22),
        (1002, 702, 1, 9002, ts("2026-11-07 09:00"), "new group after cutoff", 23),
        (1003, 600, 1, 9002, ts("2026-11-07 10:00"), "new group after cutoff 2", 24),
    ])
    insert(c_before, "group_at_me_msg", ["40001", "40027", "40020", "40100", "40050", "40003"],
           [(10, 9001, "target at", 1, ts("2026-11-07 11:00"), 1)])
    insert(c_before, "dataline_msg_table", ["40001", "40002", "40003", "40005", "40027", "40050", "40020", "40722"],
           [(1, 800, 1, 1, 1, ts("2026-12-01 10:00"), "new data line", 31)])
    insert(c_before, "pai_yi_pai_msg_id_table", ["48901", "48902"], [("k1", b"x"), ("k2", b"y")])
    insert(c_before, "recent_contact_v3_table", ["40055", "40021", "40020", "40050"], [
        (1, "u1", "target", ts("2026-11-04 10:00")), (2, "g9002", "target", ts("2026-11-07 10:00")),
    ])
    c_before.commit(); c_before.close()
    return old, before


class MergeAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="qqmerge-test-"))
        self.old, self.before = build_fixture(self.tmp)
        self.merged = self.tmp / "merged.db"
        shutil.copyfile(self.before, self.merged)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def count(self, path, table):
        c = sqlite3.connect(path)
        try:
            return c.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]
        finally:
            c.close()

    def test_preview_does_not_modify_target(self):
        before_bytes = self.merged.read_bytes()
        stats = merge_ntmsg(self.old, self.merged, CUTOFF, apply=False)
        self.assertFalse(stats["applied"])
        self.assertEqual(stats["uid_mapping"]["added"], 2)
        self.assertEqual(self.merged.read_bytes(), before_bytes)

    def test_merge_and_audit(self):
        stats = merge_ntmsg(self.old, self.merged, CUTOFF, apply=True, batch_size=2)
        self.assertTrue(stats["applied"])
        self.assertEqual(stats["uid_mapping"]["source_rows"], 4)
        self.assertEqual(stats["uid_mapping"]["target_before"], 3)
        self.assertEqual(stats["uid_mapping"]["matched"], 2)
        self.assertEqual(stats["uid_mapping"]["added"], 2)
        self.assertEqual(stats["uid_mapping"]["target_after"], 5)
        c2c = stats["tables"]["c2c_msg_table"]
        self.assertEqual(c2c["candidates"], 5)
        self.assertEqual(c2c["skipped_existing_pair"], 2)
        self.assertEqual(c2c["skipped_existing_pk"], 0)
        self.assertEqual(c2c["inserted"], 2)
        self.assertEqual(c2c["skipped_by_constraint"], 1)
        grp = stats["tables"]["group_msg_table"]
        self.assertEqual(grp["candidates"], 3)
        self.assertEqual(grp["skipped_existing_pair"], 1)
        self.assertEqual(grp["inserted"], 1)
        self.assertEqual(grp["skipped_by_constraint"], 1)
        self.assertEqual(stats["tables"]["group_at_me_msg"]["inserted"], 1)
        self.assertEqual(stats["tables"]["dataline_msg_table"]["inserted"], 1)
        self.assertEqual(stats["tables"]["pai_yi_pai_msg_id_table"]["inserted"], 1)
        self.assertEqual(stats["recent_contact_v3_table"]["inserted"], 3)

        c = sqlite3.connect(self.merged)
        try:
            rows = dict(c.execute("SELECT " + C("40001", "40020") + " FROM c2c_msg_table").fetchall())
            self.assertEqual(set(rows), {100, 101, 102, 103, 203, 204})
            self.assertEqual(rows[203], "old private restored via slot 2->5")
            self.assertNotIn(205, rows)
            slots = dict(c.execute("SELECT " + C("40001", "40027") + " FROM c2c_msg_table WHERE " + C("40001") + " IN (203,204)").fetchall())
            self.assertEqual(slots, {203: 5, 204: 7})
            self.assertEqual(c.execute("SELECT " + C("40722") + " FROM c2c_msg_table WHERE " + C("40001") + "=103").fetchone()[0], 14)
            self.assertIsNone(c.execute("SELECT " + C("40722") + " FROM c2c_msg_table WHERE " + C("40001") + "=203").fetchone()[0])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM group_at_me_msg").fetchone()[0], 2)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM dataline_msg_table").fetchone()[0], 2)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM recent_contact_v3_table").fetchone()[0], 5)
        finally:
            c.close()

        report = audit_databases(self.merged, self.old, self.before, CUTOFF)
        self.assertTrue(report["integrity"]["ok"])
        self.assertEqual(report["counts"]["c2c_msg_table"]["rows"], 6)
        self.assertEqual(report["counts"]["group_msg_table"]["rows"], 5)
        self.assertEqual(report["counts"]["group_at_me_msg"]["rows"], 2)
        self.assertEqual(report["counts"]["dataline_msg_table"]["rows"], 2)
        self.assertEqual(report["counts"]["pai_yi_pai_msg_id_table"]["rows"], 3)
        self.assertEqual(report["counts"]["recent_contact_v3_table"]["rows"], 5)
        self.assertEqual(report["mapping"]["rows"], 5)
        self.assertEqual(report["mapping"]["unmapped_c2c_local_slots"], 0)
        self.assertEqual(report["mapping"]["max_local"], 8)
        cov = report["old_coverage"]
        self.assertEqual((cov["map_old_rows"], cov["map_old_unmatched"]), (4, 0))
        self.assertEqual(cov["c2c"]["old_rows_in_scope"], 5)
        self.assertEqual(cov["c2c"]["present_by_pk"], 3)
        self.assertEqual(cov["c2c"]["absent_explained_by_same_random_time"], 1)
        self.assertEqual(cov["c2c"]["absent_explained_by_unique_conversation_key"], 1)
        self.assertEqual(cov["c2c"]["unexplained_absent"], 0)
        self.assertEqual(cov["group"]["old_rows_in_scope"], 3)
        self.assertEqual(cov["group"]["present_by_pk"], 2)
        self.assertEqual(cov["group"]["absent_explained_by_unique_conversation_key"], 1)
        self.assertEqual(cov["group"]["unexplained_absent"], 0)
        self.assertEqual(cov["recent_contact_old_only"], 0)
        pres = report["preservation"]["tables"]
        self.assertTrue(pres["c2c_msg_table"]["equal"])
        self.assertTrue(pres["group_msg_table"]["equal"])
        md = render_markdown(report)
        self.assertIn("QQNT 合并校验报告", md)
        self.assertIn("无法解释 0", md)

    def test_merge_is_restartable(self):
        first = merge_ntmsg(self.old, self.merged, CUTOFF, apply=True, batch_size=2)
        counts_after_first = {t: self.count(self.merged, t) for t in ["c2c_msg_table", "group_msg_table", "recent_contact_v3_table"]}
        second = merge_ntmsg(self.old, self.merged, CUTOFF, apply=True, batch_size=2)
        self.assertEqual(second["uid_mapping"]["added"], 0)
        self.assertEqual(second["tables"]["c2c_msg_table"]["inserted"], 0)
        self.assertEqual(second["tables"]["group_msg_table"]["inserted"], 0)
        self.assertEqual(second["recent_contact_v3_table"]["inserted"], 0)
        self.assertEqual(first["tables"]["c2c_msg_table"]["inserted"], 2)
        self.assertEqual({t: self.count(self.merged, t) for t in counts_after_first}, counts_after_first)

    def test_unmapped_slot_is_refused_before_writes(self):
        c = sqlite3.connect(self.old)
        insert(c, "c2c_msg_table", ["40001", "40002", "40003", "40005", "40027", "40050", "40020"],
               [(206, 506, 1, 1, 999, ts("2026-11-06 13:00"), "orphan slot")])
        c.commit(); c.close()
        before_counts = {t: self.count(self.merged, t) for t in ["c2c_msg_table", "nt_uid_mapping_table", "group_msg_table"]}
        with self.assertRaises(UnmappedLocalSlotError):
            merge_ntmsg(self.old, self.merged, CUTOFF, apply=True)
        after_counts = {t: self.count(self.merged, t) for t in before_counts}
        self.assertEqual(after_counts, before_counts)

    def test_cli_audit_and_preview(self):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT)
        env["PYTHONIOENCODING"] = "utf-8"
        base_cmd = [sys.executable, "-m", "qqmerge", "merge", "--old", str(self.old), "--target", str(self.merged), "--cutoff-ts", str(CUTOFF)]
        preview = subprocess.run(base_cmd, cwd=ROOT, env=env, text=True, encoding="utf-8", errors="replace", capture_output=True)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(self.count(self.merged, "c2c_msg_table"), 4)
        applied = subprocess.run(base_cmd + ["--apply", "--batch-size", "2"], cwd=ROOT, env=env, text=True, encoding="utf-8", errors="replace", capture_output=True)
        self.assertEqual(applied.returncode, 0, applied.stderr)
        out_json = self.tmp / "audit.json"
        out_md = self.tmp / "audit.md"
        audited = subprocess.run(
            [sys.executable, "-m", "qqmerge", "audit", "--merged", str(self.merged), "--old", str(self.old),
             "--before", str(self.before), "--cutoff-ts", str(CUTOFF), "--json-out", str(out_json), "--md-out", str(out_md)],
            cwd=ROOT, env=env, text=True, encoding="utf-8", errors="replace", capture_output=True,
        )
        self.assertEqual(audited.returncode, 0, audited.stdout + audited.stderr)
        data = json.loads(out_json.read_text(encoding="utf-8"))
        self.assertTrue(data["integrity"]["ok"])
        self.assertEqual(data["old_coverage"]["c2c"]["unexplained_absent"], 0)
        self.assertTrue(out_md.is_file())


if __name__ == "__main__":
    unittest.main()

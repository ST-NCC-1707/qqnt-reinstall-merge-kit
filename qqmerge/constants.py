"""Known QQNT 9.9.38 nt_msg.db table layout used by this kit.

The numeric column names and merge keys follow the public documentation in
vendor/ntqq-data-merge (Unlicense). They are intentionally data-only facts:
this package never handles QQ login keys or decryption.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TableSpec:
    name: str
    pk: str = "40001"
    time_filtered: bool = True
    dedupe_pair: tuple[str, str] | None = None
    unique_key: tuple[str, ...] | None = None
    remap_local_slot: bool = False


# Ordered list of tables that may contain old messages.
TABLE_SPECS: tuple[TableSpec, ...] = (
    TableSpec("c2c_msg_table", dedupe_pair=("40002", "40050"), unique_key=("40027", "40002", "40005"), remap_local_slot=True),
    TableSpec("group_msg_table", dedupe_pair=("40002", "40050"), unique_key=("40027", "40003", "40002")),
    TableSpec("group_at_me_msg", dedupe_pair=None),
    TableSpec("dataline_msg_table", dedupe_pair=("40002", "40050"), remap_local_slot=True),
    TableSpec("discuss_msg_table", dedupe_pair=("40002", "40050"), remap_local_slot=True),
    TableSpec("pai_yi_pai_msg_id_table", pk="48901", time_filtered=False),
)

UID_TABLE = "nt_uid_mapping_table"
UID_LOCAL = "48901"
UID_NT = "48902"
UID_NT2 = "48912"
UID_OLD = "1002"
UID_COLUMNS = (UID_LOCAL, UID_NT, UID_NT2, UID_OLD)

RECENT_TABLE = "recent_contact_v3_table"
RECENT_KEY = ("40055", "40021")

TIME_COL = "40050"
LOCAL_SLOT_COL = "40027"
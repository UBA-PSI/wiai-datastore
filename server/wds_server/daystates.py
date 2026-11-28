"""Daily vault states (PROTOCOL.md 5.3, 8.5; PLAN.md 1, 7.2): the rule that keeps the version of each record that was current at
the end of each of the last HISTORY_DAYS Berlin days, the quota drop of such versions, and the owner's list of days.

There is no snapshot table and no nightly job: the existing history retention is widened, and "the state at the end of day D"
is, for each record, the newest stored version created before the end of D."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .service import HISTORY_FLOOR_SECONDS, HISTORY_TZ

BERLIN = ZoneInfo(HISTORY_TZ)
DAY_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
BATCH = 64


def day_of(ts: int) -> date:
    return datetime.fromtimestamp(ts, BERLIN).date()


def day_start(d: date) -> int:
    """First second of the Berlin day (midnight always exists: the clock changes at 02:00 and 03:00)."""
    return int(datetime(d.year, d.month, d.day, tzinfo=BERLIN).timestamp())


def day_end(d: date) -> int:
    return day_start(d + timedelta(days=1))


def window(now: int, days: int) -> tuple[date, date]:
    """(first, last) restorable day: completed days only, today is not one of them."""
    today = day_of(now)
    return today - timedelta(days=days), today - timedelta(days=1)


def horizon(now: int, days: int) -> int:
    """End of the oldest window day. A version that was current at the end of some window day has a successor created at
    or after this instant."""
    return day_start(day_of(now) - timedelta(days=days - 1))


def is_day_state(created: int, succ_created: int, hz: int) -> bool:
    """True when the version (created at `created`, replaced at `succ_created`) was current at a Berlin midnight inside the
    window: its successor is not older than the horizon and was written on a later Berlin day."""
    return succ_created >= hz and day_of(created) < day_of(succ_created)


def parse_day(text: str) -> date | None:
    if not DAY_RE.fullmatch(text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def make_room(conn, vault_ids: list[str], keep: int, now: int, fits, protect: tuple[str, int] | None = None) -> int:
    """Drop day-only versions, oldest first, until `fits()` is true; returns how many were dropped. Everything beyond the
    newest `keep` versions and older than the floor is a day state, so it may go; the latest versions, the versions inside
    the count and the versions inside the floor never do. Dropping the vault-wide oldest candidate removes the oldest
    retained version of its record (any older one would be a candidate too), so the retained set stays a suffix.

    `protect` is (vault_id, end): a restore to the end of a day is being written into that vault, and the version of each
    record that was current at `end` is its target. Of such a record only the versions older than the target may go, so
    that the restore cannot delete what it has still to read, and the retained set stays a suffix."""
    if not vault_ids or fits():
        return 0
    marks = ",".join("?" * len(vault_ids))
    query = (
        "SELECT vault_id, record_id, version, size FROM ("
        " SELECT vault_id, record_id, version, size, created, rn,"
        "  MIN(CASE WHEN vault_id = ? AND created < ? AND succ >= ? THEN version END)"
        "   OVER (PARTITION BY vault_id, record_id) AS pmin FROM ("
        "  SELECT vault_id, record_id, version, size, created,"
        "   ROW_NUMBER() OVER (PARTITION BY vault_id, record_id ORDER BY version DESC) AS rn,"
        "   LEAD(created) OVER (PARTITION BY vault_id, record_id ORDER BY version) AS succ"
        f"  FROM record_versions WHERE vault_id IN ({marks})))"
        " WHERE rn > ? AND created <= ? AND (pmin IS NULL OR version < pmin)"
        " ORDER BY created, vault_id, record_id, version LIMIT ?")
    pv, pend = protect if protect else ("", 0)
    dropped = 0
    while True:
        rows = conn.execute(query, (pv, pend, pend, *vault_ids, keep, now - HISTORY_FLOOR_SECONDS, BATCH)).fetchall()
        for r in rows:
            conn.execute("DELETE FROM record_versions WHERE vault_id=? AND record_id=? AND version=?",
                         (r["vault_id"], r["record_id"], r["version"]))
            conn.execute("UPDATE vaults SET bytes=bytes-? WHERE vault_id=?", (r["size"], r["vault_id"]))
            dropped += 1
            if fits():
                return dropped
        if len(rows) < BATCH:
            return dropped


def days_with_changes(conn, vault_id: str, now: int, days: int) -> list[dict]:
    """Window days on which something was written, newest first."""
    first, last = window(now, days)
    out = []
    d = last
    while d >= first:
        start, end = day_start(d), day_end(d)
        n = conn.execute("SELECT COUNT(*) FROM record_versions WHERE vault_id=? AND created>=? AND created<?",
                         (vault_id, start, end)).fetchone()[0]
        if n:
            out.append({"day": d.isoformat(), "end": end, "changes": n})
        d -= timedelta(days=1)
    return out


def states_at(conn, vault_id: str, end: int, after: str, limit: int) -> dict:
    """Per record: the version that was current before `end` (null when none is stored) and the time the record was first
    written (null for records of before the server kept it), see PROTOCOL.md 8.5."""
    rows = conn.execute(
        "SELECT r.record_id, r.latest, r.deleted,"
        " (SELECT MAX(version) FROM record_versions v WHERE v.vault_id=r.vault_id AND v.record_id=r.record_id AND v.created<?) AS at_day,"
        " (SELECT MIN(version) FROM record_versions v WHERE v.vault_id=r.vault_id AND v.record_id=r.record_id) AS oldest,"
        " r.created AS first_created"
        " FROM records r WHERE r.vault_id=? AND r.record_id>? ORDER BY r.record_id LIMIT ?",
        (end, vault_id, after, limit + 1)).fetchall()
    more = len(rows) > limit
    rows = rows[:limit]
    records = []
    for r in rows:
        entry = {"id": r["record_id"], "current": r["latest"], "current_deleted": bool(r["deleted"]),
                 "version": r["at_day"], "deleted": False, "size": 0, "epoch": None, "oldest": r["oldest"],
                 "oldest_created": None, "created": r["first_created"]}
        if r["at_day"] is not None:
            v = conn.execute("SELECT deleted, size, epoch FROM record_versions WHERE vault_id=? AND record_id=? AND version=?",
                             (vault_id, r["record_id"], r["at_day"])).fetchone()
            entry.update(deleted=bool(v["deleted"]), size=0 if v["deleted"] else v["size"],
                         epoch=None if v["deleted"] else v["epoch"])
        if r["oldest"] is not None:
            entry["oldest_created"] = conn.execute(
                "SELECT created FROM record_versions WHERE vault_id=? AND record_id=? AND version=?",
                (vault_id, r["record_id"], r["oldest"])).fetchone()[0]
        records.append(entry)
    return {"records": records, "next": rows[-1]["record_id"] if more and rows else None}

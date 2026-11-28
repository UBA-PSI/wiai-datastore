"""Daily vault states (PROTOCOL 5.3, 8.5): the retention rule, quota drops, and the owner's GET /vaults/{v}/states."""

from datetime import date, datetime, timedelta

from wds_server import daystates
from wds_server.daystates import BERLIN, day_end, day_of, day_start
from wds_server.maintenance import run_maintenance

from .helpers import API, ServerTestCase, Vault
from .test_sandbox import SID, SandboxCase

BASE = date(2027, 3, 1)  # day 0 of the scenarios; the day numbers below are offsets from it


def at(day: int, hour: int = 12, minute: int = 0) -> int:
    """Berlin wall-clock time on BASE + day as Unix seconds."""
    d = BASE + timedelta(days=day)
    return int((datetime(d.year, d.month, d.day, hour, tzinfo=BERLIN) + timedelta(minutes=minute)).timestamp())


def day_name(day: int) -> str:
    return (BASE + timedelta(days=day)).isoformat()


class Rule(ServerTestCase):
    """Pure functions of daystates.py."""

    def test_day_of_and_start_across_dst(self):
        for d, hours in ((date(2026, 3, 29), 23), (date(2026, 10, 25), 25), (date(2026, 7, 1), 24)):
            self.assertEqual(day_end(d) - day_start(d), hours * 3600, d)
            self.assertEqual(day_of(day_start(d)), d)
            self.assertEqual(day_of(day_start(d) - 1), d - timedelta(days=1))
            self.assertEqual(day_of(day_end(d)), d + timedelta(days=1))
        # 23:30 and 00:30 local time are on different days, also on the days of the clock change
        for d in (date(2026, 3, 28), date(2026, 3, 29), date(2026, 10, 24), date(2026, 10, 25)):
            late = int(datetime(d.year, d.month, d.day, 23, 30, tzinfo=BERLIN).timestamp())
            early = late + 3600
            self.assertEqual((day_of(late), day_of(early)), (d, d + timedelta(days=1)))

    def test_window_and_horizon(self):
        now = at(40, 10)
        first, last = daystates.window(now, 30)
        self.assertEqual((first, last), (BASE + timedelta(days=10), BASE + timedelta(days=39)))
        self.assertEqual(daystates.horizon(now, 30), day_end(first))
        self.assertEqual(daystates.window(now, 0)[0] > daystates.window(now, 0)[1], True)  # empty without days

    def test_is_day_state(self):
        hz = day_start(BASE + timedelta(days=5))
        self.assertTrue(daystates.is_day_state(at(4, 23, 50), at(5, 0, 10), hz))
        self.assertFalse(daystates.is_day_state(at(5, 8), at(5, 9), hz))  # same day
        self.assertFalse(daystates.is_day_state(at(1), at(4, 23, 59), hz))  # successor older than the horizon


class Retention(ServerTestCase):
    def setUp(self):
        super().setUp()
        self.scope = self.env.create_scope(limits={"history_versions": 3})
        self.v = self.env.new_vault(self.scope)

    def save(self, when, name="a", **kw):
        self.env.clock.t = when
        return self.v.put_ok(name, **kw)

    def kept(self, name="a"):
        return [r[0] for r in self.env.sql("SELECT version FROM record_versions WHERE vault_id=? AND record_id=?"
                                           " ORDER BY version DESC", (self.v.vault, Vault.rid(name)))]

    def test_prune_keeps_baseline_after_many_saves(self):
        self.env.sql("SELECT 1")
        scope = self.env.create_scope(slug="ten", limits={"history_versions": 10})
        self.v = self.env.new_vault(scope)
        self.save(at(-60))  # version 1 is the state of the vault for the last 30 days
        for i in range(12):
            self.save(at(0, 9) + i * 700)
        self.assertEqual(self.kept(), list(range(13, 3, -1)) + [1])

    def test_prune_keeps_last_version_per_day(self):
        for day in range(5):
            for k in range(3):
                self.save(at(day, 12, 20 * k))
        self.assertEqual(self.kept(), [15, 14, 13, 12, 9, 6, 3])

    def test_prune_drops_intraday_versions(self):
        self.save(at(0))
        for k in range(6):
            self.save(at(1, 9, 15 * k))
        self.assertEqual(self.kept(), [7, 6, 5, 1])  # the day-0 state, the three newest, nothing else of day 1

    def test_day_state_expires_after_window(self):
        scope = self.env.create_scope(slug="one", limits={"history_versions": 1})
        self.v = self.env.new_vault(scope)
        self.save(at(0))
        self.save(at(1))
        self.assertEqual(self.kept(), [2, 1])
        self.env.clock.t = at(30)  # day 0 is the oldest restorable day
        run_maintenance(self.env.svc)
        self.assertEqual(self.kept(), [2, 1])
        self.env.clock.t = at(31)
        run_maintenance(self.env.svc)
        self.assertEqual(self.kept(), [2])
        self.assertEqual(self.env.sql("SELECT bytes FROM vaults WHERE vault_id=?", (self.v.vault,))[0][0], 100)

    def test_tombstone_is_day_state(self):
        scope = self.env.create_scope(slug="one", limits={"history_versions": 1})
        self.v = self.env.new_vault(scope)
        self.save(at(0))
        self.env.clock.t = at(1)
        self.assertEqual(self.v.delete("a", 1).status, 200)
        self.env.clock.t = at(2)
        self.assertEqual(self.v.put("a", if_match=2).status, 200)
        self.assertEqual(self.kept(), [3, 2, 1])
        self.env.clock.t = at(3)
        d = self.c.get(f"{self.v.path}/states?day={day_name(1)}", self.v.auth).json()
        self.assertEqual([(e["version"], e["deleted"], e["size"], e["epoch"]) for e in d["records"]], [(2, True, 0, None)])

    def test_delete_prunes_with_day_states(self):
        scope = self.env.create_scope(slug="one", limits={"history_versions": 1})
        self.v = self.env.new_vault(scope)
        self.save(at(0))
        self.save(at(1))
        self.env.clock.t = at(2)
        self.assertEqual(self.v.delete("a", 2).status, 200)
        self.assertEqual(self.kept(), [3, 2, 1])
        usage = self.c.get(self.v.path + "/usage", self.v.auth).json()
        self.assertEqual(usage["bytes"], 200)

    def test_maintenance_sweep_drops_by_the_same_rule(self):
        self.save(at(0))
        for k in range(5):
            self.save(at(1, 9) + 100 * k)  # all inside the ten-minute floor: nothing is dropped on write
        self.assertEqual(self.kept(), [6, 5, 4, 3, 2, 1])
        self.env.clock.t = at(1, 12)
        run_maintenance(self.env.svc)
        self.assertEqual(self.kept(), [6, 5, 4, 1])  # 3 and 2 are intraday versions, 1 is the state at the end of day 0

    def test_cached_bytes_stay_exact(self):
        for day in range(6):
            for k in range(4):
                self.save(at(day, 10, 20 * k), size=100 + 7 * day + k)
        self.v.delete("a", self.v.record_versions["a"])
        real = self.env.sql("SELECT COALESCE(SUM(size),0) FROM record_versions WHERE vault_id=?", (self.v.vault,))[0][0]
        self.assertEqual(self.env.sql("SELECT bytes FROM vaults WHERE vault_id=?", (self.v.vault,))[0][0], real)

    def test_purge_history_removes_day_states(self):
        self.save(at(0), size=150)
        self.save(at(1))
        self.env.clock.t = at(2)
        self.assertEqual(self.c.delete(f"{self.v.path}/records/{Vault.rid('a')}/versions", self.v.auth).json(), {"freed": 150})
        d = self.c.get(f"{self.v.path}/states?day={day_name(0)}", self.v.auth).json()
        self.assertEqual([(e["version"], e["oldest"]) for e in d["records"]], [(None, 2)])  # unknown, not "absent"

    def test_rekey_list_includes_day_states(self):
        self.save(at(0))
        self.save(at(1))
        self.save(at(2))
        self.save(at(3))
        self.save(at(3, 13))
        m = self.v.invite()
        m.redeem()
        self.assertEqual(self.v.revoke(m.slot).status, 200)
        d = self.c.get(f"{self.v.path}/rekey", self.v.auth).json()
        self.assertEqual(sorted(i["version"] for i in d["items"]), self.kept()[::-1])
        self.assertGreaterEqual(len(d["items"]), 4)


class Sandbox(SandboxCase):
    def test_sandbox_keeps_no_day_states(self):
        v = self.vault()
        self.assertEqual(self.env.svc.history_days(v.scope), 0)
        self.env.clock.t = at(0)
        v.put_ok("a")
        self.env.clock.t = at(1)
        v.put_ok("a")
        v.put_ok("a")
        v.put_ok("a")  # history_versions is 2 in the sandbox
        self.env.clock.t = at(2)
        v.put_ok("a")
        kept = [r[0] for r in self.env.sql("SELECT version FROM record_versions WHERE vault_id=? ORDER BY version DESC", (v.vault,))]
        self.assertEqual(kept, [5, 4])
        d = self.c.get(f"{v.path}/states", v.auth).json()
        self.assertEqual((d["history_days"], d["days"]), (0, []))
        self.assertError(self.c.get(f"{v.path}/states?day={day_name(1)}", v.auth), 404, "not_found")
        self.assertEqual(self.c.get(v.path + "/usage", v.auth).json()["limits"]["history_days"], 0)
        self.assertEqual(self.c.get(f"{API}/scopes/{SID}").json()["limits"]["history_days"], 0)


class Quota(ServerTestCase):
    def setUp(self):
        super().setUp()
        self.env.clock.t = at(0)

    def save(self, v, day, name, size, hour=12, **kw):
        self.env.clock.t = at(day, hour)
        r = v.put(name, size=size, if_match=v.record_versions.get(name), if_none_match=name not in v.record_versions, **kw)
        if r.status in (200, 201):
            v.record_versions[name] = r.json()["version"]
        return r

    def kept(self, v, name):
        return [r[0] for r in self.env.sql("SELECT version FROM record_versions WHERE vault_id=? AND record_id=?"
                                           " ORDER BY version DESC", (v.vault, Vault.rid(name)))]

    def test_quota_drops_oldest_day_states_before_507_vault(self):
        [v] = self.env.quota_scope(vault_bytes=1000, history_versions=1)
        for day in range(3):
            self.assertEqual(self.save(v, day, "a", 300).status, 200 if day else 201)
        self.assertEqual(self.kept(v, "a"), [3, 2, 1])
        self.assertEqual(self.save(v, 3, "b", 200).status, 201)  # 1100 used: the oldest day state of a goes
        self.assertEqual(self.kept(v, "a"), [3, 2])
        self.assertEqual(self.c.get(v.path + "/usage", v.auth).json()["bytes"], 800)
        self.assertEqual(self.save(v, 3, "c", 300).status, 201)  # 1100 again: version 2 of a goes
        self.assertEqual(self.kept(v, "a"), [3])

    def test_quota_drops_day_states_across_scope(self):
        a, b = self.env.quota_scope(vaults=2, scope_bytes=1500, vault_bytes=1500, history_versions=1)
        self.save(a, 0, "x", 400)
        self.save(a, 1, "x", 400)
        self.save(a, 2, "x", 400)
        self.assertEqual(self.kept(a, "x"), [3, 2, 1])
        # b is far below its own limit, but the scope is full: a's oldest day state is dropped for it
        self.assertEqual(self.save(b, 3, "y", 400).status, 201)
        self.assertEqual(self.kept(a, "x"), [3, 2])
        self.assertEqual(self.c.get(a.path + "/usage", a.auth).json()["bytes"], 800)

    def test_quota_never_drops_last_n_floor_or_latest(self):
        [v] = self.env.quota_scope(vault_bytes=1000, history_versions=2)
        for day in range(3):
            self.save(v, day, "a", 300)
        self.assertEqual(self.kept(v, "a"), [3, 2, 1])  # 2 = newest two, 1 = day state
        r = self.save(v, 2, "b", 500)  # needs 1400: version 1 goes, 1100 is still too much
        self.assertEqual((r.status, r.json()["limit"]), (507, "vault_bytes"))
        self.assertEqual(self.kept(v, "a"), [3, 2, 1])  # the whole write was rolled back, the drop with it
        self.assertEqual(self.c.get(v.path + "/usage", v.auth).json()["bytes"], 900)
        # versions inside the ten-minute floor are not dropped either
        self.env.clock.t = at(2, 12, 5)
        self.assertEqual(self.save(v, 2, "b", 500, hour=12).status, 507)

    def test_quota_drop_keeps_suffix(self):
        [v] = self.env.quota_scope(vault_bytes=1000, history_versions=1)
        for day in range(3):
            self.save(v, day, "a", 300)
        self.save(v, 3, "b", 200)  # drops version 1 of a
        self.env.clock.t = at(4)
        d = self.c.get(f"{v.path}/states?day={day_name(0)}", v.auth).json()
        entry = {e["id"]: e for e in d["records"]}[Vault.rid("a")]
        self.assertEqual((entry["version"], entry["oldest"]), (None, 2))  # unknown, not "did not exist"
        d = self.c.get(f"{v.path}/states?day={day_name(1)}", v.auth).json()
        self.assertEqual({e["id"]: e["version"] for e in d["records"]}, {Vault.rid("a"): 2, Vault.rid("b"): None})

    def test_roster_and_delete_are_never_refused_for_quota(self):
        [v] = self.env.quota_scope(vault_bytes=1000, history_versions=1)
        self.save(v, 0, "a", 450)
        self.save(v, 1, "a", 450)  # 900 used, version 1 is a day state
        self.assertEqual(self.save(v, 1, "b", 200, hour=13).status, 201)  # 1100: the day state goes, the write is accepted
        self.assertEqual(self.kept(v, "a"), [2])
        self.assertEqual(self.save(v, 1, "c", 400, hour=14).status, 507)  # nothing droppable is left
        self.env.clock.t = at(1, 15)
        self.assertEqual(v.delete("a", v.record_versions["a"]).status, 200)  # deletions are never refused
        self.assertEqual(self.save(v, 1, "c", 400, hour=16).status, 201)

    def test_roster_change_drops_day_states_before_507_vault(self):
        [v] = self.env.quota_scope(vault_bytes=9000, history_versions=1)
        for day in range(3):
            self.save(v, day, "a", 3000)
        self.assertEqual(self.kept(v, "a"), [3, 2, 1])  # the vault is full of day states
        self.env.clock.t = at(3)
        v.invite()  # an invitation does not need a free vault: the oldest day state goes
        self.assertEqual(self.kept(v, "a"), [3, 2])

    def test_roster_change_drops_day_states_before_507_scope(self):
        a, b = self.env.quota_scope(vaults=2, scope_bytes=6000, vault_bytes=9000, history_versions=1)
        for day in range(3):
            self.save(a, day, "x", 1000)
            self.save(b, day, "y", 1000, hour=13)
        self.env.clock.t = at(3)
        a.invite()
        used = self.env.sql("SELECT COALESCE(SUM(bytes + roster_bytes),0) FROM vaults")[0][0]
        self.assertLessEqual(used, 6000 + self.env.sql("SELECT SUM(roster_bytes) FROM vaults")[0][0])
        self.assertEqual(self.kept(a, "x"), [3, 2])  # the oldest, by time, went first

    def test_restore_day_protects_the_targets_when_a_write_needs_room(self):
        [v] = self.env.quota_scope(vault_bytes=1500, history_versions=1)
        for day in range(3):
            self.save(v, day, "a", 300)
        self.save(v, 0, "b", 300, hour=13)
        self.save(v, 2, "b", 300, hour=13)
        self.assertEqual((self.kept(v, "a"), self.kept(v, "b")), ([3, 2, 1], [2, 1]))  # full: 1500
        # Day 1 is being restored: a2 and b1 are what the restore still has to read. Only a1 may go, which is too little.
        r = self.save(v, 3, "c", 600, query="?keep_day=" + day_name(1))
        self.assertEqual((r.status, r.json()["limit"]), (507, "vault_bytes"))
        self.assertEqual((self.kept(v, "a"), self.kept(v, "b")), ([3, 2, 1], [2, 1]))
        # Room for one more is made out of a1 alone.
        self.assertEqual(self.save(v, 3, "c", 300, query="?keep_day=" + day_name(1)).status, 201)
        self.assertEqual((self.kept(v, "a"), self.kept(v, "b")), ([3, 2], [2, 1]))
        # Without the day, the oldest day states go whatever they are.
        self.assertEqual(self.save(v, 3, "d", 300).status, 201)
        self.assertEqual(self.kept(v, "b"), [2])

    def test_restore_day_protects_the_targets_when_the_scope_is_full(self):
        a, b = self.env.quota_scope(vaults=2, scope_bytes=1800, vault_bytes=9000, history_versions=1)
        for day in range(3):
            self.save(a, day, "x", 300, hour=12)
            self.save(b, day, "y", 300, hour=13)
        self.assertEqual((self.kept(a, "x"), self.kept(b, "y")), ([3, 2, 1], [3, 2, 1]))
        self.assertEqual(self.save(a, 3, "z", 900, query="?keep_day=" + day_name(1)).status, 201)
        # x1 and y1 are the oldest; x2 is a target of the restore and stays, y2 is another vault's and goes
        self.assertEqual((self.kept(a, "x"), self.kept(b, "y")), ([3, 2], [3]))

    def test_keep_day_must_be_a_day(self):
        [v] = self.env.quota_scope(vault_bytes=1500, history_versions=1)
        self.assertError(self.save(v, 0, "a", 100, query="?keep_day=yesterday"), 400, "bad_request")

class States(ServerTestCase):
    def setUp(self):
        super().setUp()
        self.v = self.env.new_vault()
        self.env.clock.t = at(0)

    def write(self, day, name, hour=12, **kw):
        self.env.clock.t = at(day, hour)
        return self.v.put_ok(name, **kw)

    def states(self, query="", auth=None, status=200):
        r = self.c.get(f"{self.v.path}/states{query}", auth or self.v.auth)
        self.assertEqual(r.status, status, r)
        return r.json()

    def test_states_days_window_excludes_today(self):
        self.write(0, "a")
        self.env.clock.t = at(0, 20)
        d = self.states()
        self.assertEqual((d["history_days"], d["timezone"], d["today"], d["days"]), (30, "Europe/Berlin", day_name(0), []))
        self.assertError(self.c.get(f"{self.v.path}/states?day={day_name(0)}", self.v.auth), 404, "not_found")
        self.env.clock.t = at(1, 0, 5)
        d = self.states()
        self.assertEqual(d["days"], [{"day": day_name(0), "end": day_end(BASE), "changes": 1}])

    def test_states_days_only_with_changes(self):
        self.write(0, "a")
        self.write(0, "b", hour=13)
        self.write(2, "a")
        self.write(2, "a", hour=13)
        self.write(2, "c", hour=14)
        self.env.clock.t = at(4)
        d = self.states()
        self.assertEqual([(x["day"], x["changes"]) for x in d["days"]], [(day_name(2), 3), (day_name(0), 2)])

    def test_states_day_entries_version_deleted_oldest(self):
        self.write(0, "a", size=120)
        self.write(1, "a", size=130)
        self.write(0, "c", size=140, hour=13)
        self.env.clock.t = at(1)
        self.assertEqual(self.v.delete("c", 1).status, 200)
        self.write(1, "b", size=150, hour=15)
        self.env.clock.t = at(2)
        by = lambda day: {e["id"]: e for e in self.states("?day=" + day_name(day))["records"]}
        d0 = by(0)
        a, b, c = (Vault.rid(n) for n in "abc")
        self.assertEqual(d0[a]["version"], 1)
        self.assertEqual((d0[a]["current"], d0[a]["current_deleted"], d0[a]["size"], d0[a]["epoch"], d0[a]["deleted"]),
                         (2, False, 120, 1, False))
        self.assertEqual((d0[b]["version"], d0[b]["oldest"], d0[b]["current"]), (None, 1, 1))  # did not exist yet
        self.assertEqual((d0[c]["version"], d0[c]["current_deleted"]), (1, True))
        self.assertGreater(d0[b]["oldest_created"], self.states()["days"][0]["end"] - 86400 * 2)
        d1 = by(1)
        self.assertEqual((d1[a]["version"], d1[a]["size"]), (2, 130))
        self.assertEqual((d1[c]["version"], d1[c]["deleted"], d1[c]["size"], d1[c]["epoch"]), (2, True, 0, None))
        self.assertEqual((d1[b]["version"], d1[b]["oldest"]), (1, 1))  # written on day 1, so it existed at its end
        end0 = self.states("?day=" + day_name(0))["end"]
        self.assertEqual((d0[a]["created"] < end0, d0[b]["created"] >= end0), (True, True))  # when the record was first written
        self.assertEqual(self.states("?day=" + day_name(1))["end"], day_end(BASE + timedelta(days=1)))

    def test_record_created_after_the_day_is_absent_even_when_its_early_versions_are_pruned(self):
        scope = self.env.create_scope(slug="three", limits={"history_versions": 3})
        v = self.env.new_vault(scope)
        self.env.clock.t = at(0)
        v.put_ok("z")
        for i in range(8):  # a is created on day 5 and saved so often that version 1 is long gone
            self.env.clock.t = at(5, 9) + 700 * i
            v.put_ok("a")
        self.env.clock.t = at(6)
        kept = [r[0] for r in self.env.sql("SELECT version FROM record_versions WHERE vault_id=? AND record_id=? ORDER BY version DESC",
                                           (v.vault, Vault.rid("a")))]
        self.assertEqual(kept, [8, 7, 6])
        d = self.c.get(f"{v.path}/states?day={day_name(0)}", v.auth).json()
        entry = {e["id"]: e for e in d["records"]}[Vault.rid("a")]
        self.assertEqual((entry["version"], entry["oldest"], entry["created"]), (None, 6, at(5, 9)))
        self.assertGreaterEqual(entry["created"], d["end"])  # so the client knows: it did not exist yet
        # a record of before the server kept the time stays "unknown"
        self.env.sql("UPDATE records SET created=NULL WHERE vault_id=?", (v.vault,))
        d = self.c.get(f"{v.path}/states?day={day_name(0)}", v.auth).json()
        self.assertIsNone({e["id"]: e for e in d["records"]}[Vault.rid("a")]["created"])

    def test_states_paging_after_limit(self):
        names = [f"r{i}" for i in range(5)]
        for n in names:
            self.write(0, n)
        self.env.clock.t = at(1)
        seen, after = [], ""
        while True:
            d = self.states(f"?day={day_name(0)}&limit=2" + (f"&after={after}" if after else ""))
            self.assertLessEqual(len(d["records"]), 2)
            seen += [e["id"] for e in d["records"]]
            after = d["next"]
            if not after:
                break
        self.assertEqual(seen, sorted(Vault.rid(n) for n in names))
        self.assertEqual(len(self.states(f"?day={day_name(0)}")["records"]), 5)

    def test_states_owner_only(self):
        reader = self.v.invite(role="read")
        reader.redeem()
        writer = self.v.invite(role="write")
        writer.redeem()
        pending = self.v.invite(role="read")
        self.assertError(self.c.get(f"{self.v.path}/states", reader.auth), 403, "forbidden")
        self.assertError(self.c.get(f"{self.v.path}/states?day={day_name(0)}", writer.auth), 403, "forbidden")
        self.assertEqual(self.c.get(f"{self.v.path}/states", pending.auth).status, 403)  # not redeemed yet
        self.assertEqual(self.c.get(f"{self.v.path}/states", {}).status, 401)
        self.assertEqual(self.v.revoke(writer.slot).status, 200)
        self.assertEqual(self.c.get(f"{self.v.path}/states", writer.auth).status, 401)
        self.assertEqual(self.states()["days"], [])

    def test_states_bad_and_out_of_window_day(self):
        self.write(0, "a")
        self.env.clock.t = at(40)
        for bad in ("x", "2027-13-01", "2027-02-30", "20270301", "2027-3-1", ""):
            self.assertError(self.c.get(f"{self.v.path}/states?day={bad}", self.v.auth), 400, "bad_request")
        for bad in ("limit=0", "limit=x", "after=zz", "after=" + "A" * 43 + "!"):
            self.assertError(self.c.get(f"{self.v.path}/states?day={day_name(30)}&{bad}", self.v.auth), 400, "bad_request")
        self.assertEqual(self.c.get(f"{self.v.path}/states?day={day_name(30)}&limit=5000", self.v.auth).status, 200)  # clamped
        self.assertEqual(self.c.get(f"{self.v.path}/states?day={day_name(39)}", self.v.auth).status, 200)
        for out in (day_name(40), day_name(41), day_name(9), "2020-01-01", "2099-01-01"):
            self.assertError(self.c.get(f"{self.v.path}/states?day={out}", self.v.auth), 404, "not_found")
        self.assertEqual(self.c.get(f"{self.v.path}/states?day={day_name(10)}", self.v.auth).status, 200)

    def test_states_allowed_read_only_and_suspended(self):
        self.write(0, "a")
        self.env.clock.t = at(2)
        self.env.disk[0] = 0.9
        self.assertEqual(self.states(f"?day={day_name(0)}")["records"][0]["version"], 1)
        self.env.disk[0] = 0.1
        self.c.patch_json(f"{API}/admin/scopes/{self.v.scope}", {"status": "suspended"}, self.env.op)
        self.assertEqual(len(self.states()["days"]), 1)

    def test_deleted_vault_is_gone(self):
        self.assertEqual(self.c.delete(self.v.path, self.v.auth).status, 200)
        self.assertError(self.c.get(f"{self.v.path}/states", self.v.auth), 410, "vault_deleted")


class Surface(ServerTestCase):
    def test_migration_6_creates_created_index(self):
        rows = self.env.sql("SELECT sql FROM sqlite_master WHERE type='index' AND name='record_versions_created'")
        self.assertEqual(len(rows), 1)
        self.assertIn("(vault_id, created)", rows[0][0])
        self.assertGreaterEqual(self.env.sql("PRAGMA user_version")[0][0], 6)

    def test_migration_7_adds_the_creation_time_of_records(self):
        cols = [r[1] for r in self.env.sql("PRAGMA table_info(records)")]
        self.assertIn("created", cols)
        self.assertGreaterEqual(self.env.sql("PRAGMA user_version")[0][0], 7)
        from wds_server.db import MIGRATIONS
        v = self.env.new_vault()
        v.put_ok("a")
        rid = Vault.rid("a")
        want = self.env.sql("SELECT created FROM record_versions WHERE vault_id=? AND record_id=? AND version=1", (v.vault, rid))[0][0]
        self.env.sql("UPDATE records SET created=NULL")
        with self.env.svc.db.connection() as conn:
            conn.execute(MIGRATIONS[7][1])  # the backfill: from version 1 where it is still stored
            conn.commit()
        self.assertEqual(self.env.sql("SELECT created FROM records WHERE vault_id=?", (v.vault,))[0][0], want)

    def test_limits_publish_history_days(self):
        scope = self.env.create_scope()
        self.assertEqual(self.c.get(f"{API}/scopes/{scope['scope']}").json()["limits"]["history_days"], 30)
        v = self.env.new_vault(scope)
        self.assertEqual(self.c.get(v.path + "/usage", v.auth).json()["limits"]["history_days"], 30)

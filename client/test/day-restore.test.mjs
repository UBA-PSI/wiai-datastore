// Daily states: the Client methods dayStates, planDayRestore, runDayRestore and undoDayRestore (PROTOCOL 5.3, 8.5, 11; PLAN 8.1)
// against the in-memory fake server, whose clock the tests move from day to day.
import test from 'node:test';
import assert from 'node:assert/strict';
import { core, I, setupVault, newClient, addMember, rejects, seq } from './helpers.mjs';
import { berlinDayStart, addDays } from './fake-server.mjs';

const D0 = '2027-03-01';
const dayName = (n) => addDays(D0, n);
function at(ctx, day, hour = 12) { ctx.world.server.nowFn = () => berlinDayStart(addDays(D0, day)) + hour * 3600; }
const names = (list) => list.map((p) => p.name).sort();
const kept = (ctx, name) => ctx.founder._rid(name).then((rid) => ctx.world.server.vaults.get(ctx.created.vaultId).records.get(rid).versions.map((v) => v.version));
const vault = (ctx) => ctx.world.server.vaults.get(ctx.created.vaultId);

// A vault with history of three days. At the end of day 0 it held: a=1, b=1, c=1, d=1, u=1, files/x.bin, notes/.index with item 1.
// Then: a changes on day 1 and day 2, b on day 2, c is deleted on day 1, e is created on day 1, u changes on day 1 and its history is purged on
// day 2, the internal record .wds/labels changes on day 1. "Now" is day 3.
async function story(opts = {}) {
  const ctx = await setupVault({ world: { scope: { limits: { history_versions: 2 } } } });
  at(ctx, 0, 9);
  const f = ctx.founder;
  await f.put('a', { x: 1 }); await f.put('b', { x: 1 }); await f.put('c', { x: 1 }); await f.put('d', { x: 1 }); await f.put('u', { x: 1 });
  await f.put('files/x.bin', seq(64, 3), { mime: 'application/x-test' });
  await f.put('notes/1', { title: 'one' }); await f.put('notes/.index', { wds: 'collection/1', items: { 1: { v: 1 } } });
  await f.put('.wds/labels', { l: 1 });
  at(ctx, 1);
  await f.put('a', { x: 2 }); await f.delete('c'); await f.put('e', { x: 1 }); await f.put('u', { x: 2 }); await f.put('.wds/labels', { l: 2 });
  await f.put('notes/2', { title: 'two' }); await f.put('notes/.index', { wds: 'collection/1', items: { 1: { v: 1 }, 2: { v: 2 } } });
  at(ctx, 2);
  await f.put('a', { x: 3 }); await f.put('b', { x: 9 });
  await f.deleteHistory('u');
  at(ctx, 3);
  return ctx;
}

test('dayStates lists the days with changes, newest first', async () => {
  const ctx = await story();
  const d = await ctx.founder.dayStates();
  assert.equal(d.historyDays, 30);
  assert.equal(d.today, dayName(3));
  assert.deepEqual(d.days.map((x) => x.day), [dayName(2), dayName(1), dayName(0)]);
  assert.ok(d.days.every((x) => x.changes > 0 && x.end === berlinDayStart(addDays(x.day, 1))));
  assert.equal(d.days[2].changes, 8);   // nine records were written, but the history of u was purged
});

test('plan classifies put, recreate, delete, unchanged, unknown, absent', async () => {
  const ctx = await story();
  const plan = await ctx.founder.planDayRestore(dayName(0));
  assert.equal(plan.day, dayName(0));
  assert.deepEqual(names(plan.puts), ['a', 'b', 'c', 'notes/.index']);
  const put = (n) => plan.puts.find((p) => p.name === n);
  assert.equal(put('a').target, 1); assert.equal(put('a').base, 3); assert.equal(put('a').baseDeleted, false);
  assert.equal(put('b').target, 1); assert.equal(put('b').base, 2);
  assert.equal(put('c').target, 1); assert.equal(put('c').base, 2); assert.equal(put('c').baseDeleted, true);   // recreated over its tombstone
  assert.equal(put('notes/.index').index, true); assert.equal(put('a').index, false);
  assert.deepEqual(names(plan.dels), ['e', 'notes/2']);   // they did not exist at the end of day 0
  assert.deepEqual(plan.unknown, [{ rid: await ctx.founder._rid('u'), name: 'u' }]);   // its history was purged: no state from that day
  assert.equal(plan.internal, 1);
  assert.equal(plan.same, 3);   // d, files/x.bin and notes/1 did not change
  assert.equal(plan.bytes, plan.puts.reduce((s, p) => s + p.size, 0));
  // planning writes nothing
  assert.equal((await ctx.founder.get('a')).x, 3);
});

test('plan to a later day is smaller; a day with no changes since needs nothing', async () => {
  const ctx = await story();
  const p1 = await ctx.founder.planDayRestore(dayName(1));
  assert.deepEqual(names(p1.puts), ['a', 'b']);   // a and b changed after day 1; c stays deleted
  assert.deepEqual(p1.dels, []);
  const p2 = await ctx.founder.planDayRestore(dayName(2));
  assert.equal(p2.puts.length + p2.dels.length, 0);
});

test('plan skips .wds/ records and equal content (idempotent re-run)', async () => {
  const ctx = await story();
  const f = ctx.founder;
  // a record whose value was changed and changed back: other version numbers, the same content
  await f.put('d', { x: 5 }); await f.put('d', { x: 1 });
  const plan = await f.planDayRestore(dayName(0));
  assert.ok(!plan.puts.some((p) => p.name === 'd'));
  assert.ok(!plan.puts.some((p) => p.name.startsWith('.wds/')));
  const res = await f.runDayRestore(plan);
  assert.deepEqual([res.written, res.deleted, res.conflicts, res.failed], [4, 2, [], []]);
  const again = await f.planDayRestore(dayName(0));
  assert.deepEqual([again.puts.length, again.dels.length], [0, 0]);   // everything now has the content of that day
  assert.equal(again.unknown.length, 1);
  assert.deepEqual(await f.get('a'), { x: 1 });
  const idle = await f.runDayRestore(again);
  assert.deepEqual([idle.written, idle.deleted, idle.undo.entries.length], [0, 0, 0]);
});

test('run writes items, then .index, then deletes, and restores the values', async () => {
  const ctx = await story();
  const f = ctx.founder;
  const plan = await f.planDayRestore(dayName(0));
  const before = ctx.world.server.requests.length;
  const progress = [];
  const res = await f.runDayRestore(plan, { onProgress: (d, n) => progress.push([d, n]) });
  assert.deepEqual([res.written, res.deleted, res.conflicts, res.failed], [4, 2, [], []]);
  assert.deepEqual(progress[progress.length - 1], [6, 6]);
  const rids = new Map(); for (const n of ['a', 'b', 'c', 'e', 'notes/.index', 'notes/2']) rids.set(await f._rid(n), n);
  const writes = ctx.world.server.requests.slice(before).filter((r) => r.method !== 'GET').map((r) => r.method + ' ' + rids.get(/records\/([^/?]+)/.exec(r.path)[1]));
  assert.deepEqual(writes.slice(0, 3).map((w) => w.split(' ')[0]), ['PUT', 'PUT', 'PUT']);
  assert.deepEqual(writes.slice(0, 3).sort(), ['PUT a', 'PUT b', 'PUT c']);   // the items first
  assert.equal(writes[3], 'PUT notes/.index');                                // then the index
  assert.deepEqual(writes.slice(4).sort(), ['DELETE e', 'DELETE notes/2']);   // then the deletions
  assert.deepEqual(await f.get('a'), { x: 1 });
  assert.deepEqual(await f.get('b'), { x: 1 });
  assert.deepEqual(await f.get('c'), { x: 1 });
  assert.equal(await f.get('e'), undefined);
  assert.equal(await f.get('notes/2'), undefined);
  assert.deepEqual(await f.get('notes/.index'), { wds: 'collection/1', items: { 1: { v: 1 } } });
  assert.deepEqual(await f.get('u'), { x: 2 });   // unknown: untouched
  assert.deepEqual(await f.get('.wds/labels'), { l: 2 });
  const bin = await f.getRecord('files/x.bin');
  assert.equal(bin.mime, 'application/x-test'); assert.deepEqual(Array.from(bin.value), Array.from(seq(64, 3)));
  assert.equal(res.undo.day, dayName(0));
  assert.equal(res.undo.entries.length, 6);
  // the old state stays in the history: another device sees ordinary changes, and the version numbers only grew
  assert.equal((await f.history('a')).current, 4);
});

test('another device sees a restore as an ordinary change', async () => {
  const ctx = await story();
  const other = newClient(ctx.world, { storage: core.memoryStorage() });
  const sess = await other.unlock({ accessId: ctx.created.accessId, passphrase: ctx.passphrase });
  assert.equal(sess.role, 'owner');
  assert.deepEqual(await other.get('a'), { x: 3 });
  const plan = await ctx.founder.planDayRestore(dayName(0));
  await ctx.founder.runDayRestore(plan);
  const changed = await other.checkRemote();
  const byName = Object.fromEntries(changed.map((c) => [c.name, c]));
  assert.ok(byName.a && byName.a.version === 4 && byName.a.deleted === false);
  assert.deepEqual(await other.get('a'), { x: 1 });   // no rollback error: the version only went up
  assert.equal(await other.get('e'), undefined);
});

test('run reports 412 as conflict and does not force', async () => {
  const ctx = await story();
  const f = ctx.founder;
  const plan = await f.planDayRestore(dayName(0));
  const other = newClient(ctx.world, { storage: core.memoryStorage() });
  await other.unlock({ accessId: ctx.created.accessId, passphrase: ctx.passphrase });
  await other.get('a'); await other.put('a', { x: 'written meanwhile' });
  const res = await f.runDayRestore(plan);
  assert.deepEqual(res.conflicts, ['a']);
  assert.equal(res.written, 3);
  assert.deepEqual(await other.get('a'), { x: 'written meanwhile' });
  assert.ok(!res.undo.entries.some((e) => e[0] === plan.puts.find((p) => p.name === 'a').rid));
  // a second plan shows what is left, and running it finishes the job
  const rest = await f.planDayRestore(dayName(0));
  assert.deepEqual(names(rest.puts), ['a']);
  const done = await f.runDayRestore(rest);
  assert.deepEqual([done.written, done.conflicts], [1, []]);
  assert.deepEqual(await f.get('a'), { x: 1 });
  // the same with a server that answers 412 for one record (failPreconditions)
  const ctx2 = await story();
  const plan2 = await ctx2.founder.planDayRestore(dayName(0));
  const ridB = await ctx2.founder._rid('b');
  ctx2.world.server.failPreconditions = (rid) => rid === ridB;
  const res2 = await ctx2.founder.runDayRestore(plan2);
  assert.deepEqual(res2.conflicts, ['b']);
  assert.equal(res2.written, 3);
});

test('run keeps going after a value_too_large and reports it', async () => {
  const ctx = await setupVault();
  at(ctx, 0);
  const f = ctx.founder;
  await f.put('big', seq(20000, 1)); await f.put('small', { x: 1 });
  at(ctx, 1);
  await f.put('big', seq(10, 1)); await f.put('small', { x: 2 });
  at(ctx, 2);
  const plan = await f.planDayRestore(dayName(0));
  assert.deepEqual(names(plan.puts), ['big', 'small']);
  ctx.world.server.scopes.get(ctx.world.scope).limits.max_value_bytes = 1000;   // lowered after the plan was made
  const res = await f.runDayRestore(plan);
  assert.deepEqual(res.failed, [{ name: 'big', code: 'value_too_large' }]);
  assert.equal(res.written, 1);
  assert.deepEqual(await f.get('small'), { x: 1 });
  assert.equal((await f.getRecord('big')).length, 10);
});

test('commit mismatch aborts, with what was done so far', async () => {
  const ctx = await story();
  const f = ctx.founder;
  const forge = async (name, version) => {
    const rid = await f._rid(name);
    const v = vault(ctx).records.get(rid).versions.find((x) => x.version === version);
    v.commit = I.b64u(I.randomBytes(32));
  };
  await forge('b', 1);
  await rejects(f.planDayRestore(dayName(0)), core.errors.IntegrityError, /commit/);
  // forged after the plan: the run stops at that record; earlier writes are reported in e.restore (the undo log is not lost)
  const ctx2 = await story();
  const plan = await ctx2.founder.planDayRestore(dayName(0));
  // forge the target of the last put the run writes, so at least one write comes before it (the order follows the record IDs)
  const last = plan.puts.filter((p) => !p.index).at(-1);
  assert.ok(plan.puts.filter((p) => !p.index).length >= 2);
  vault(ctx2).records.get(last.rid).versions.find((x) => x.version === last.target).commit = I.b64u(I.randomBytes(32));
  const e = await rejects(ctx2.founder.runDayRestore(plan), core.errors.IntegrityError, /commit/);
  assert.ok(e.restore && e.restore.undo.entries.length >= 1 && e.restore.written >= 1);
});

test('a lost connection aborts the run and keeps the undo log', async () => {
  const ctx = await story();
  const plan = await ctx.founder.planDayRestore(dayName(0));
  let puts = 0;
  ctx.world.server.beforeRequest = (m) => { if (m === 'PUT' && ++puts === 3) throw new TypeError('fetch failed'); };
  const e = await rejects(ctx.founder.runDayRestore(plan), core.errors.OfflineError);
  ctx.world.server.beforeRequest = null;
  assert.equal(e.restore.undo.entries.length, 2);
});

test('preflight: non-owner, rekey_pending, read_only, suspended, restore_too_large', async () => {
  const ctx = await story();
  // a member
  const { member } = await addMember(ctx, 'write');
  await rejects(member.planDayRestore(dayName(0)), core.errors.AuthError, /forbidden/);
  await rejects(member.dayStates(), core.errors.AuthError);
  // read-only service and a suspended scope
  const server = ctx.world.server, scope = server.scopes.get(ctx.world.scope);
  server.readOnly = true;
  await rejects(ctx.founder.planDayRestore(dayName(0)), core.errors.WDSError, /read_only/);
  server.readOnly = false;
  scope.status = 'suspended';
  await rejects(ctx.founder.planDayRestore(dayName(0)), core.errors.WDSError, /scope_suspended/);
  scope.status = 'active';
  // free space is not checked (day states fill a vault on purpose), but old values that cannot fit in a vault at all are refused
  const used = (await ctx.founder.usage()).bytes;
  scope.limits.vault_bytes = used + 50;
  assert.ok((await ctx.founder.planDayRestore(dayName(0))).bytes > 50);
  scope.limits.vault_bytes = 50;
  const e = await rejects(ctx.founder.planDayRestore(dayName(0)), core.errors.QuotaError, /restore_too_large/);
  assert.ok(e.need > 50 && e.free === 50);
  scope.limits.vault_bytes = 209715200;
  // an unfinished re-encryption: remove the member
  await ctx.founder.revoke([member.s.slotId], { rekey: false });
  assert.equal(ctx.founder.status().rekeyPending, true);
  const r = await rejects(ctx.founder.planDayRestore(dayName(0)), core.errors.UsageError, /rekey_pending/);
  assert.equal(r.code, 'rekey_pending');
  await ctx.founder.resumeRekey();
  const plan = await ctx.founder.planDayRestore(dayName(0));
  assert.ok(plan.puts.length > 0);
  await rejects(ctx.founder.planDayRestore('2027-3-1'), core.errors.UsageError);
});

test('a record created after the day is absent, also when its early versions were pruned', async () => {
  const ctx = await story();
  const f = ctx.founder;
  for (let i = 0; i < 6; i++) await f.put('z', { n: i });   // created on day 3, six saves: only the newest two versions are kept
  const rid = await f._rid('z');
  assert.deepEqual(await kept(ctx, 'z'), [5, 6]);
  at(ctx, 4);
  const plan = await f.planDayRestore(dayName(2));
  assert.deepEqual(plan.dels.map((p) => p.name), ['z']);   // not "unknown": it did not exist at the end of day 2
  assert.ok(!plan.unknown.some((u) => u.rid === rid));
  // a record of before the server kept the creation time stays unknown
  vault(ctx).records.get(rid).created = null;
  const old = await f.planDayRestore(dayName(2));
  assert.deepEqual(old.unknown.map((u) => u.name), ['z']);
});

test('the writes of a restore name the day, so that the server keeps what is still to be read', async () => {
  const ctx = await story();
  const f = ctx.founder;
  const plan = await f.planDayRestore(dayName(0));
  const before = ctx.world.server.requests.length;
  await f.runDayRestore(plan);
  const puts = ctx.world.server.requests.slice(before).filter((r) => r.method === 'PUT');
  assert.equal(puts.length, 4);
  assert.ok(puts.every((r) => r.path.endsWith('?keep_day=' + dayName(0))));
  await f.put('a', { x: 'ordinary' });   // an ordinary write names nothing
  assert.ok(!ctx.world.server.requests.at(-1).path.includes('keep_day'));
});

test('run reports every write as it happens (onEntry), also when it is cut off', async () => {
  const ctx = await story();
  const plan = await ctx.founder.planDayRestore(dayName(0));
  const seen = [];
  let puts = 0;
  ctx.world.server.beforeRequest = (m) => { if (m === 'PUT' && ++puts === 4) throw new TypeError('fetch failed'); };
  const e = await rejects(ctx.founder.runDayRestore(plan, { onEntry: (x) => seen.push(x) }), core.errors.OfflineError);
  ctx.world.server.beforeRequest = null;
  assert.equal(seen.length, 3);
  assert.deepEqual(seen, e.restore.undo.entries);
});

test('undo reports what became of each entry, and a cut-off undo can go on without spurious conflicts', async () => {
  const ctx = await story();
  const f = ctx.founder;
  const res = await f.runDayRestore(await f.planDayRestore(dayName(0)));
  const remaining = res.undo.entries.slice();
  const settle = (e, outcome) => { if (outcome !== 'failed') remaining.splice(remaining.indexOf(e), 1); };
  let puts = 0;
  ctx.world.server.beforeRequest = (m) => { if (m === 'PUT' && ++puts === 3) throw new TypeError('fetch failed'); };
  await rejects(f.undoDayRestore({ day: res.undo.day, entries: res.undo.entries.slice() }, { onSettled: settle }), core.errors.OfflineError);
  ctx.world.server.beforeRequest = null;
  assert.ok(remaining.length > 0 && remaining.length < res.undo.entries.length);
  const back = await f.undoDayRestore({ day: res.undo.day, entries: remaining.slice() }, { onSettled: settle });
  assert.deepEqual([back.conflicts, back.failed], [[], []]);   // what was undone before is not reported as changed since
  assert.equal(remaining.length, 0);
  assert.deepEqual(await f.get('a'), { x: 3 });
  assert.equal(await f.get('c'), undefined);
  // outcomes: a quota error can be tried again, a changed record and a pruned version are final
  const ctx2 = await story();
  const g = ctx2.founder;
  const r2 = await g.runDayRestore(await g.planDayRestore(dayName(0)));
  await g.put('a', { x: 'later' });
  const vb = vault(ctx2).records.get(await g._rid('b'));
  vb.versions = vb.versions.filter((v) => v.version !== 2);
  const outcomes = [];
  await g.undoDayRestore({ day: r2.undo.day, entries: r2.undo.entries.slice() }, { onSettled: (e, o) => outcomes.push(o) });
  assert.deepEqual(outcomes.sort(), ['conflict', 'done', 'done', 'done', 'done', 'gone']);
});

test('run moves rollback pins forward', async () => {
  const ctx = await story();
  const f = ctx.founder;
  const rid = await f._rid('a');
  assert.equal(f.s.seen.get(rid), 3);
  const plan = await f.planDayRestore(dayName(0));
  await f.runDayRestore(plan);
  assert.equal(f.s.seen.get(rid), 4);
  assert.deepEqual(f.s.known.get(rid), { version: 4, deleted: false });
  // the pin is kept: a server that served the old version number now would be caught
  const fresh = newClient(ctx.world, { storage: ctx.world.storage });
  await fresh.unlock({ accessId: ctx.created.accessId, passphrase: ctx.passphrase });
  vault(ctx).records.get(rid).versions.pop();   // the server "forgets" the newest version
  await rejects(fresh.get('a'), core.errors.IntegrityError, /rolled back/);
});

test('undo restores the pre-restore versions, deletes what restore recreated, recreates what restore deleted', async () => {
  const ctx = await story();
  const f = ctx.founder;
  const plan = await f.planDayRestore(dayName(0));
  const res = await f.runDayRestore(plan);
  const back = await f.undoDayRestore(res.undo, { onProgress: () => {} });
  assert.deepEqual([back.restored, back.deleted, back.conflicts, back.failed], [5, 1, [], []]);
  assert.deepEqual(await f.get('a'), { x: 3 });
  assert.deepEqual(await f.get('b'), { x: 9 });
  assert.equal(await f.get('c'), undefined);    // restore recreated it, undo deletes it again
  assert.deepEqual(await f.get('e'), { x: 1 });  // restore deleted it, undo recreates it
  assert.deepEqual(await f.get('notes/2'), { title: 'two' });
  assert.deepEqual(await f.get('notes/.index'), { wds: 'collection/1', items: { 1: { v: 1 }, 2: { v: 2 } } });
  // and a plan to the same day is as long as the first one
  const again = await f.planDayRestore(dayName(0));
  assert.deepEqual([names(again.puts), names(again.dels)], [names(plan.puts), names(plan.dels)]);
});

test('undo skips records changed since', async () => {
  const ctx = await story();
  const f = ctx.founder;
  const res = await f.runDayRestore(await f.planDayRestore(dayName(0)));
  await f.put('a', { x: 'later' });
  const back = await f.undoDayRestore(res.undo);
  assert.deepEqual(back.conflicts, ['a']);
  assert.deepEqual(await f.get('a'), { x: 'later' });
  assert.deepEqual(await f.get('b'), { x: 9 });
});

test('undo reports pruned versions', async () => {
  const ctx = await story();
  const f = ctx.founder;
  const res = await f.runDayRestore(await f.planDayRestore(dayName(0)));
  const rid = await f._rid('b');
  const rec = vault(ctx).records.get(rid);
  rec.versions = rec.versions.filter((v) => v.version !== 2);   // the version before the restore is gone
  const back = await f.undoDayRestore(res.undo);
  assert.equal(back.failed.length, 1);
  assert.equal(back.failed[0].code, 'gone');
  assert.equal(back.restored, 4);
  assert.deepEqual(await f.get('b'), { x: 1 });   // stays as restored
  await rejects(f.undoDayRestore({ entries: [['x']] }), core.errors.UsageError);
});

test('day states are kept per day, only when something changed, and expire after 30 days', async () => {
  const ctx = await setupVault({ world: { scope: { limits: { history_versions: 1 } } } });
  const f = ctx.founder;
  at(ctx, 0); await f.put('a', 'v1');
  at(ctx, 0, 18); await f.put('a', 'v2');
  at(ctx, 5); await f.put('a', 'v3');
  assert.deepEqual(await kept(ctx, 'a'), [2, 3]);   // v1 was replaced on the same day, v2 is the state of the end of day 0
  at(ctx, 30);
  assert.equal((await f.dayStates()).days.at(-1).day, dayName(0));
  await f.put('a', 'v4');
  assert.deepEqual(await kept(ctx, 'a'), [2, 3, 4]);   // v2 was current at the end of days 0 to 4, v3 until day 29
  at(ctx, 34); await f.put('a', 'v5');
  assert.deepEqual(await kept(ctx, 'a'), [2, 3, 4, 5]);   // day 5 is still in the window of 30 days
  at(ctx, 35); await f.put('a', 'v6');
  assert.deepEqual(await kept(ctx, 'a'), [3, 4, 5, 6]);   // days 0 to 4 have left the window: v2 goes
  // without day states (the sandbox)
  const sb = await setupVault({ world: { server: { historyDays: 0 }, scope: { limits: { history_versions: 1 } } } });
  at(sb, 0); await sb.founder.put('a', 1); at(sb, 1); await sb.founder.put('a', 2); at(sb, 2); await sb.founder.put('a', 3);
  assert.deepEqual(await kept(sb, 'a'), [3]);
  assert.deepEqual((await sb.founder.dayStates()).days, []);
});

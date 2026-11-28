// The export and restore page (docs/site/export.html) in a browser, against the fake server and the test bundle of the library
// (the page is filled in like the service does: CSP, base, script tag). Day travel: the fake server's clock.
import { test, expect } from '@playwright/test';
import { readFileSync, writeFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { startTestWorld, openApp, createVaultViaUi, unlockViaUi, nodeClient, tmpDir, writePage, SRI, VERSION, dialog } from './ui-helpers.mjs';
import { berlinDayStart, addDays } from './fake-server.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const TEMPLATE = readFileSync(join(HERE, '..', '..', 'docs', 'site', 'export.html'), 'utf8');
const D0 = '2027-03-01';
const dayName = (n) => addDays(D0, n);

let w;
test.beforeEach(async () => { w = await startTestWorld(); });
test.afterEach(async () => { await w.close(); });

function at(day, hour = 12) { w.world.server.nowFn = () => berlinDayStart(addDays(D0, day)) + hour * 3600; }

// The page as the service serves it. noTool: a library without the tool API (like 1.0.0).
function pageUrl({ noTool = false } = {}) {
  const base = w.service.replace(/\/$/, '');
  const csp = "default-src 'none'; script-src 'unsafe-inline' 'wasm-unsafe-eval' " + base + "/client/; style-src 'unsafe-inline'; img-src data: blob:; connect-src " + base + "/api/; base-uri 'none'; form-action 'none'";
  const shim = noTool ? '<script>(function(){var c=WDS.connect;WDS.connect=function(o){var s=c(o);delete s.vaultTool;return s;};})();</script>' : '';
  const tag = '<script src="' + w.service + 'client/wds-' + VERSION + '.js" integrity="' + SRI + '" crossorigin="anonymous"></script>' + shim;
  let html = TEMPLATE.split('{{csp}}').join(csp).split('{{base}}').join(base).split('{{script_tag}}').join(tag);
  html = html.replace('WDS.connect({ scope: scope, baseUrl: BASE })', 'WDS.connect({ scope: scope, baseUrl: BASE, escrowPins: ' + JSON.stringify(w.pins) + ' })');
  const p = join(tmpDir(), 'export-' + Math.random().toString(36).slice(2) + '.html');
  writeFileSync(p, html);
  return 'file://' + p;
}

async function makeVault() {
  const owner = nodeClient(w), passphrase = 'purple-elephant-marching-slowly';
  const created = await owner.createVault({ passphrase });
  return { owner, passphrase, accessId: created.accessIdDisplay };
}
// days: day 0 a=1 b=1; day 1 a=2, b deleted, c created; now: day 2
async function story(v) {
  v = v || await makeVault();
  at(0); await v.owner.put('a', { x: 1 }); await v.owner.put('b', { x: 1 });
  at(1); await v.owner.put('a', { x: 2 }); await v.owner.delete('b'); await v.owner.put('c', { x: 1 });
  at(2);
  return v;
}
async function open(browser, v, { locale = 'en-US', noTool = false } = {}) {
  const context = await browser.newContext({ locale, acceptDownloads: true });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.errors = errors;
  await page.goto(pageUrl({ noTool }));
  await page.locator('#scope').fill(w.scope);
  await page.locator('#access').fill(v.accessId);
  await page.locator('#go').click();
  const dlg = dialog(page);
  await dlg.locator('[data-wds=passphrase]').fill(v.passphrase);
  await dlg.locator('[data-wds=unlock-submit]').click();
  await expect(page.locator('#tools')).toBeVisible();
  return page;
}

for (const [lang, locale, T] of [
  ['en', 'en-US', { done: 'Done. 2 entries put back, 1 removed.', put: '2 entries will be put back', del: '1 entries did not exist then', check: 'Check', restore: 'Restore',
    closed: 'I have closed the app on all devices.', undo: 'Undo the restore of ' + D0, undone: 'Done. 2 entries put back, 1 removed, 0 left alone' }],
  ['de', 'de-DE', { done: 'Fertig. 2 Einträge zurückgesetzt, 1 entfernt.', put: '2 Einträge werden auf ihren Stand', del: '1 Einträge gab es damals noch nicht', check: 'Prüfen', restore: 'Wiederherstellen',
    closed: 'Ich habe die App auf allen Geräten geschlossen.', undo: 'Wiederherstellung vom ' + D0 + ' rückgängig machen', undone: 'Fertig. 2 Einträge zurückgesetzt, 1 entfernt, 0 unangetastet' }],
]) {
  test('export page restore: plan, confirm, run, undo (' + lang + ')', async ({ browser }) => {
    const v = await story();
    const page = await open(browser, v, { locale });
    expect(await page.locator('html').getAttribute('lang')).toBe(lang);
    // the days with changes, newest first
    await expect(page.locator('#day option')).toHaveCount(2);
    expect(await page.locator('#day option').evaluateAll((os) => os.map((o) => o.value))).toEqual([dayName(1), dayName(0)]);
    expect(await page.locator('#restoreGo').count()).toBe(0);   // nothing to confirm before the check
    await page.locator('#day').selectOption(dayName(0));
    await page.getByRole('button', { name: T.check, exact: true }).click();
    await expect(page.locator('#summary')).toContainText(T.put);
    await expect(page.locator('#summary')).toContainText(T.del);
    await expect(page.locator('#summary')).toContainText('a');
    // the button needs the confirmation
    await expect(page.locator('#restoreGo')).toBeDisabled();
    await page.getByLabel(T.closed).check();
    await expect(page.locator('#restoreGo')).toBeEnabled();
    await page.locator('#restoreGo').click();
    await expect(page.locator('#rmsg')).toContainText(T.done);
    expect(await v.owner.get('a')).toEqual({ x: 1 });
    expect(await v.owner.get('b')).toEqual({ x: 1 });
    expect(await v.owner.get('c')).toBeUndefined();
    // the log for undoing is kept in this browser and shown
    await expect(page.locator('#undo')).toHaveText(T.undo);
    await page.locator('#undo').click();
    await expect(page.locator('#rmsg')).toContainText(T.undone);
    expect(await v.owner.get('a')).toEqual({ x: 2 });
    expect(await v.owner.get('b')).toBeUndefined();
    expect(await v.owner.get('c')).toEqual({ x: 1 });
    await expect(page.locator('#undoBox')).toBeHidden();
    expect(page.errors).toEqual([]);
  });
}

test('the language switch redraws the summary and the days', async ({ browser }) => {
  const v = await story();
  const page = await open(browser, v);
  await page.locator('#day').selectOption(dayName(0));
  await page.getByRole('button', { name: 'Check', exact: true }).click();
  await expect(page.locator('#summary')).toContainText('2 entries will be put back');
  await page.getByRole('button', { name: 'Deutsch' }).click();
  await expect(page.locator('#summary')).toContainText('2 Einträge werden auf ihren Stand');
  await expect(page.locator('#day option').first()).toContainText('deutsche Zeit');
  expect(await page.locator('#day').inputValue()).toBe(dayName(0));
});

test('a record that changed while the restore ran is reported, not overwritten; the page offers a re-run', async ({ browser }) => {
  const v = await story();
  const page = await open(browser, v);
  await page.locator('#day').selectOption(dayName(0));
  await page.getByRole('button', { name: 'Check', exact: true }).click();
  await expect(page.locator('#summary')).toContainText('will be put back');
  await v.owner.get('a'); await v.owner.put('a', { x: 'meanwhile' });
  await page.getByLabel('I have closed the app on all devices.').check();
  await page.locator('#restoreGo').click();
  await expect(page.locator('#rmsg')).toContainText('1 entries changed while the restore ran');
  expect(await v.owner.get('a')).toEqual({ x: 'meanwhile' });
  await page.getByRole('button', { name: 'Run the restore again' }).click();
  await expect(page.locator('#summary')).toContainText('1 entries will be put back');
  await page.getByLabel('I have closed the app on all devices.').check();
  await page.locator('#restoreGo').click();
  await expect(page.locator('#rmsg')).toContainText('Done. 1 entries put back, 0 removed.');
  expect(await v.owner.get('a')).toEqual({ x: 1 });
});

test('the result of a check belongs to its day: another choice drops it, and the summary names the day', async ({ browser }) => {
  const v = await story();
  const page = await open(browser, v);
  await page.locator('#day').selectOption(dayName(0));
  await page.getByRole('button', { name: 'Check', exact: true }).click();
  await expect(page.locator('#summary')).toContainText('Result of the check for');
  await expect(page.locator('#summary')).toContainText(new Date(dayName(0) + 'T12:00:00Z').toLocaleDateString('en-GB', { timeZone: 'UTC', dateStyle: 'full' }));
  await expect(page.locator('#restoreGo')).toBeVisible();
  await page.locator('#day').selectOption(dayName(1));
  await expect(page.locator('#summary')).toBeHidden();
  expect(await page.locator('#restoreGo').count()).toBe(0);   // no way to run the plan of the other day
  await page.getByRole('button', { name: 'Check', exact: true }).click();
  await expect(page.locator('#summary')).toContainText('Result of the check for');
  expect(await v.owner.get('a')).toEqual({ x: 2 });   // nothing was written
});

test('a restore that was cut off and run again is undone as a whole', async ({ browser }) => {
  const v = await story();
  const page = await open(browser, v);
  await page.locator('#day').selectOption(dayName(0));
  await page.getByRole('button', { name: 'Check', exact: true }).click();
  await expect(page.locator('#summary')).toContainText('will be put back');
  let puts = 0;
  w.world.server.beforeRequest = (m) => { if (m === 'PUT' && ++puts === 2) throw new TypeError('fetch failed'); };
  await page.getByLabel('I have closed the app on all devices.').check();
  await page.locator('#restoreGo').click();
  await expect(page.locator('#rmsg')).toContainText('could not be written');
  w.world.server.beforeRequest = null;
  await expect(page.locator('#undo')).toBeVisible();   // the writes that were made are on the list for undoing
  await page.getByRole('button', { name: 'Check', exact: true }).click();
  await expect(page.locator('#summary')).toContainText('will be put back');
  await page.getByLabel('I have closed the app on all devices.').check();
  await page.locator('#restoreGo').click();
  await expect(page.locator('#rmsg')).toContainText('Done.');
  expect(await v.owner.get('a')).toEqual({ x: 1 });
  expect(await v.owner.get('b')).toEqual({ x: 1 });
  expect(await v.owner.get('c')).toBeUndefined();
  await page.locator('#undo').click();
  await expect(page.locator('#rmsg')).toContainText('Done. 2 entries put back, 1 removed, 0 left alone');   // the second run did not replace the first run's list
  expect(await v.owner.get('a')).toEqual({ x: 2 });
  expect(await v.owner.get('b')).toBeUndefined();
  expect(await v.owner.get('c')).toEqual({ x: 1 });
  await expect(page.locator('#undoBox')).toBeHidden();
  expect(page.errors).toEqual([]);
});

test('messages: read-only service, nothing to restore, no earlier states', async ({ browser }) => {
  const v = await story();
  const page = await open(browser, v);
  w.world.server.readOnly = true;
  await page.getByRole('button', { name: 'Check', exact: true }).click();
  await expect(page.locator('#rmsg')).toContainText('read-only');
  w.world.server.readOnly = false;
  await page.locator('#day').selectOption(dayName(1));   // the vault already is as it was at the end of day 1
  await page.getByRole('button', { name: 'Check', exact: true }).click();
  await expect(page.locator('#summary')).toContainText('Nothing to restore');
  // a vault that was written today only has no restorable day
  const fresh = await makeVault();
  at(5); await fresh.owner.put('x', 1);
  const p2 = await open(browser, fresh);
  await expect(p2.locator('#noDays')).toBeVisible();
  await expect(p2.locator('#picker')).toBeHidden();
});

test('non-owner sees the owner notice and can still export', async ({ browser }) => {
  const v = await makeVault();
  const invite = await v.owner.createInvite({ role: 'write' });   // before the clock moves: an invite expires in a few days
  const member = nodeClient(w);
  await member.redeemInvite({ inviteCode: invite.code.display, passphrase: 'member-passphrase-number-one' });
  await story(v);
  const page = await open(browser, { accessId: member.s.accessId, passphrase: 'member-passphrase-number-one' });
  await expect(page.locator('#notOwner')).toBeVisible();
  await expect(page.locator('#owner')).toBeHidden();
  const dl = page.waitForEvent('download');
  await page.locator('#exportGo').click();
  expect((await dl).suggestedFilename()).toBe(w.scope + '-export.zip');
  await expect(page.locator('#msg')).toContainText('entries are in the ZIP file');
});

test('page without vaultTool (an older library) still exports through the vault dialog', async ({ browser }) => {
  const v = await story();
  const page = await open(browser, v, { noTool: true });
  await expect(page.locator('#oldLib')).toBeVisible();
  await expect(page.locator('#owner')).toBeHidden();
  await page.locator('#exportGo').click();
  const dlg = dialog(page);
  const dl = page.waitForEvent('download');
  await dlg.getByRole('button', { name: 'Export everything (ZIP, unencrypted)' }).click();
  expect((await dl).suggestedFilename()).toBe(w.scope + '-export.zip');
});

test('collection after a day restore: the app reloads the list, edits an item, the title updates, no orphan or duplicate appears', async ({ browser }) => {
  const context = await browser.newContext();
  const page = await openApp(context, w, { page: writePage('coll.html') });
  const vault = await createVaultViaUi(page);
  const idOf = vault.accessId.replace(/-/g, '');
  await page.evaluate(() => { window.notes = store.collection('notes/', { meta: (v) => ({ title: v.title }) }); });
  at(0);
  await page.evaluate(async () => { await notes.load(); await notes.set('a', { title: 'A one' }); await notes.set('b', { title: 'B one' }); await notes._flush(); });
  at(1);
  await page.evaluate(async () => { await notes.set('a', { title: 'A two' }); await notes.set('c', { title: 'C one' }); await notes._flush(); });
  at(2);
  // the owner restores day 0 from another device (the export page does the same)
  const owner = nodeClient(w);
  await owner.unlock({ accessId: idOf, passphrase: vault.passphrase });
  const plan = await owner.planDayRestore(dayName(0));
  expect(plan.puts.map((p) => p.name).sort()).toEqual(['notes.index', 'notes/a']);
  expect(plan.dels.map((p) => p.name)).toEqual(['notes/c']);
  const res = await owner.runDayRestore(plan);
  expect([res.written, res.deleted, res.conflicts.length, res.failed.length]).toEqual([2, 1, 0, 0]);
  // the page learns about it like about any other device's change, then reloads its list
  await page.evaluate(() => WDS.internals.testHooks.checkNow());
  await expect.poll(() => page.evaluate(() => notes.items().map((e) => e.id + ':' + e.meta.title).sort().join(','))).toBe('a:A one,b:B one');
  expect(await page.evaluate(async () => (await notes.getAll()).map((e) => e.value.title).sort())).toEqual(['A one', 'B one']);
  await page.evaluate(async () => { await notes.set('a', { title: 'A three' }); await notes._flush(); });
  expect(await page.evaluate(() => notes.items().map((e) => e.id + ':' + e.meta.title).sort().join(','))).toBe('a:A three,b:B one');
  const index = await owner.get('notes.index');
  expect(Object.keys(index.items).sort()).toEqual(['a', 'b']);
  expect(index.items.a.m.title).toBe('A three');
  expect((await owner.list('notes/')).map((r) => r.name).filter((n) => !n.endsWith('.index')).sort()).toEqual(['notes/a', 'notes/b']);
  // and a new item still works after the restore
  await page.evaluate(async () => { await notes.add({ title: 'D new' }); await notes._flush(); });
  expect(await page.evaluate(() => notes.items().map((e) => e.meta.title).sort().join(','))).toBe('A three,B one,D new');
  expect(page.errors).toEqual([]);
});

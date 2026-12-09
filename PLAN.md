# WIAI Datastore – design

End-to-end encrypted key-value storage for single-file web apps built by non-experts at the WIAI faculty
(Otto-Friedrich-Universität Bamberg). Apps run from `file://`, from a localhost web server or inside Electron and
store their data on a faculty server that only ever receives ciphertext. One exception by design: whoever holds the
faculty's escrow private key can decrypt every vault (§2, §5.9).

This document describes the system as built: the decisions, the threat model and how the code implements them. Decisions
and changes made during the implementation are recorded, in order, in [`IMPLEMENTATION-LOG.md`](IMPLEMENTATION-LOG.md).

**Status.**

- *Designed and reviewed:* three adversarial review rounds (two of the design, one of the client) and a final review of
  the implementation, see "Review log".
- *Built and tested in the repository:* wire protocol (`PROTOCOL.md`); server (`server/wds_server`: data API, operator API,
  dashboard with login.psi, privacy page, documentation and export routes, maintenance sweeps); client library
  (`client/src`, bundle `client/dist/wds-1.0.0.js`, real escrow pins); tools `wds-keygen`, `wds-recover`, `wds-verify`;
  documentation and export page (`docs/site`); example app `examples/zeit-notizen` (time tracking and notes with
  attachments); infrastructure (§12). Test suites: `scripts/test-server.sh`,
  `scripts/test-client.sh`, `scripts/test-integration.sh` (Chromium, Firefox, WebKit), `scripts/test-tools.sh`,
  `scripts/test-examples.sh`.
- *Deployed* behind the university's reverse proxy (https://wiai.uni-bamberg.de/datastore/): the current state – data API, dashboard,
  privacy page (marked as draft until the data protection officer has reviewed it), `llms.txt`, documentation, export
  page and the reviewed library build (its hash equals `client/dist/hashes.json`). Demo scope
  `zeitnotizen-demo-xn8kp9` for the example app. The login.psi application is registered, its key is on the VM, and login.psi
  forwards dashboard logins to the university IdP.
- *Round D, deployed 2026-11-25:* the public sandbox scope `sandbox-000000` (§17), collections, per-name conflict handlers, `getMany`,
  the `remove()` result, autosave handles with lock snapshots, stable `data-wds` attributes on every library control, the
  dashboard prompt with the scope's settings and a CLAUDE.md / AGENTS.md section, wds-verify with sandbox target and locale-proof
  dialogs, and the documentation sections on porting, collections, conflicts in code, lock and unlock, and `wds-verify.json`.
  The rebuilt library has a new hash (1.0.0 is not frozen).
  `wds-verify --target sandbox` on the example app passes against production. The repository is public at
  https://github.com/UBA-PSI/wiai-datastore (MIT, fresh history). The first dashboard login with a university account works.
- *Clean-room porting trials* (a Claude with only the public documents and a clone of the public repository): round E (the predecessor of the
  example app), rounds F and G (the "Literaturliste"; in round G porting.md Example 1 still had its shape) and round H (an equipment
  inventory unrelated to the examples: IndexedDB with composite keys, photos, a JSON backup; 31 passed, 0 failed, 0 warnings including
  `--migration-delete`). All passed wds-verify in the sandbox. Round H then cut the library and the guides down (IMPLEMENTATION-LOG).
- *Round I (complexity reduction; the principle: a small, app-agnostic core, and edge cases go to the app developer's Claude):* lock = reload (no `onLock`/`onUnlock`), one `onConflict` handler, one `onChange` event, `store.openVault()` as the one place for members, access sheet, export and lock, non-interactive notices and a sandbox corner badge, language from `<html lang>`, `get` returning a Blob or a JSON value, a smaller `migrateLocal`, one documented `wds-verify` use; the guides are at most 350 and 150 lines and `llms.txt` holds the only copy of the rules (IMPLEMENTATION-LOG, round I). The round's review then fixed the base of a save (the version the page last read or wrote; a re-read while an autosave editor holds text does not move it), sent `theirs`/`merged` of an autosave through `onChange({ remote: true })` only, made a second `onChange`/`onConflict` handler a `UsageError`, made a failed security check and a redeemed invitation dialogs with OK, emptied the page before the lock's reload (Firefox form restore), let a cancelled re-unlock offer the backup, split `migrateLocal` into copy (first start) and delete (second start, after asking), removed the real-scope test path (`readJoinCode`, `deleteVault`, the prompt's test-vault paragraphs, the dashboard's test hint) and made the sandbox wds-verify's default target. The owner decisions of the round were then applied (round J, IMPLEMENTATION-LOG): no key file; the breach check through the datastore server (`GET /pwned/<prefix>`); one English text for Claude that is also the CLAUDE.md section; the join code as the only enrollment (the sandbox is open); no recovery contact (the emergency code with the 72 h wait is the only recovery path); no manual key renewal; no "Download both"; "Notfallcode" for what a person sees; fewer dashboard knobs (§16).
- *Pending:* escrow private keys
  into KeePassXC (current and spare apart) and deletion of the generated files; review of the privacy page by the data
  protection officer; deploying the frozen 1.0.0 build (round K, not deployed yet); committing and enabling the GitHub
  Pages site; a pilot with one real app; the open points in §16.

**Normative wire format:** [`PROTOCOL.md`](PROTOCOL.md) specifies encodings, key derivations, envelopes, roster,
HTTP endpoints and error codes exactly. Where this document and `PROTOCOL.md` differ on byte-level or HTTP details,
`PROTOCOL.md` wins.

---

## 1. Decisions

| Topic | Decision |
|---|---|
| Clients | Single-file HTML apps via `file://`, localhost, Electron. No File System Access API. |
| Address | `https://wiai.uni-bamberg.de/datastore/` (path on an existing host the operator controls; operator decision: no own subdomain, a later move would be handled then, §16). |
| Unlock | Access ID + own passphrase (min. 12 characters, strength estimate, breach check against Pwned Passwords through the datastore server, which sends only the first five characters of the SHA-1 and never sees the passphrase). Argon2id in the browser. |
| Key loss | Faculty escrow, always on. Escrow key set (plus a spare set) only in the operator's KeePassXC. |
| Scope creation | Self-service on the dashboard (§10), login via login.psi. Allowed: everyone whose login.psi e-mail ends in `@uni-bamberg.de` and who has no matriculation number (= staff of all faculties; confirmed), at most 5 active scopes per person (operators exempt). Co-admins listed on a scope may log in and manage it. Operator can suspend scopes and block users. |
| App users | Key only, no Uni login. |
| Vault model | One vault per user inside an app scope; the owner shares the whole vault via invite codes with role `write` or `read`; one human owner per vault in v1 (plus escrow). |
| Revocation | Access ends immediately; then all data, **including history**, is re-encrypted under a new key (resumable). |
| Records | Values up to a few MB (default limit 10 MB plaintext); text/JSON and binary. |
| History | Server keeps the last N versions per record (and every version younger than 10 minutes). |
| Daily states | Besides that, per record the version that was current at the end of each of the last 30 Berlin days (tombstones included), so the owner can put the whole vault back to how it was at the end of a chosen day. No snapshot table, no nightly job: the history retention rule is widened (PROTOCOL 5.3). The server cannot roll back by itself: the record AAD binds the version number, the commitments are per version and clients keep a pin (highest version seen per record, §5.5), so a restore is the owner's client reading the old versions and writing them as new versions. Old apps are not changed; the restore page is served by the datastore (§8.3). Only the owner restores (a policy: a write member can already restore single records with `showHistory`). Day states count against the vault quota and are the first thing dropped under quota pressure. |
| Offline | Online only, with "download backup" on failure. |
| Library | Loaded with a single `<script src=… integrity=… crossorigin>` tag (Subresource Integrity), immutable versioned URLs. |
| Verification | Server accepts only well-formed envelopes; static and dynamic checks via `wds-verify`, run by the developer's Claude. No gate at scope creation. |
| Quotas | Operator sets global limits and per-scope ceilings (Ansible); a scope's admins change its limits within the ceilings on the dashboard; the operator does the same for any scope (operator view, `cli limits` or `PATCH /admin/scopes`). |
| Stack | Python 3.13 with `python3-starlette` 0.46.1, `python3-uvicorn` 0.32.0 and `python3-nacl` 1.5.0 **from Debian 13 packages**, no pip, no other third-party package; SQLite; own VM; unattended security upgrades. Node only on developer machines (build, tests, tools). |
| Languages | Code, identifiers, developer docs: English. Dashboard, privacy page and end-user texts: German and English (German addresses users with "Sie"). |

## 2. Threat model

**Protected against**

- *Honest-but-curious operator, database or backup copies:* see ciphertext and metadata (2.1). Exception by design:
  whoever holds the escrow private key can decrypt every vault (§5.9). User-facing texts must state this exception;
  "the server only sees ciphertext" must never appear without it.
- *Malicious server answering requests* (compromised VM, proxy or host): cannot read data; cannot move blobs between
  vaults, names or versions; cannot add its own key to a vault's member list (signed roster, §5.6); cannot substitute
  the escrow key (pinned in the library); cannot serve a modified library (SRI). It can delete data, withhold updates,
  serve stale data to a client on a device that has not seen newer state, and run offline guessing attacks against
  passphrases (§5.2).
- *Revoked members:* lose server access at once and cannot decrypt anything written later. After the re-encryption
  finishes they also cannot decrypt a later database copy – except backups taken before it finished, for their
  retention period. They keep what they already downloaded. On a device that has never seen the newer roster, a
  colluding server could replay an old roster (§5.5).
- *Lay developer mistakes:* no unencrypted path exists in the library; the server rejects non-envelopes; `wds-verify`
  smoke-tests the app.

**Daily states and the dishonest server.** A server can withhold versions or hide days (it already can delete data); within the
retained set, staleness is not detected, content cannot be forged (AAD, commitment). The client does not check which day a version
belongs to: the server's creation times are not authenticated, and the time a writer puts into a record comes from that
device's clock, which can be wrong by hours, so a check against it would either raise false alarms or catch nothing. A restore is
only as good as the server's honesty about which version was current at the end of a day: it can answer with a version that is
older or newer than the true one (or say that a record did not exist), never with content that was not written by a member. Owner-only is a policy, not a security boundary: a
write member can already restore records one by one with `showHistory`.

**Not protected against:** a malicious app (it sees plaintext), XSS or foreign scripts in an app, malware on the user's
device, weak passphrases that pass the checks, the escrow key holder, read members writing data if the server colludes
(read-only is enforced by the server only, §5.7).

### 2.1 What the server learns

Scope and app name; number of vaults per scope; number of records, padded sizes, write times and which records change
together (the daily-states endpoint only aggregates write times the server already has); vault members as anonymous slots with roles, and per slot whether an invite was used or redeemed. IP addresses are held in memory for the rate limiter's
window only; neither the server nor the reverse proxy writes a request log (§11, §12). Unauthenticated callers learn whether an access ID
exists. It does not learn record names, contents or the persons behind slots.

For the dashboard (staff, not app users) the server stores the login.psi user ID, name and e-mail address in a session
(idle timeout 2 h, absolute 12 h), co-admin entries of scopes, and audit entries naming the user ID (kept one year, no IP
addresses). The matriculation number from login.psi is checked and never stored.

## 3. Concepts

- **Operator** – faculty service owner: global settings, ceilings, escrow, recovery. Listed in the server
  configuration (`[dashboard] operators`).
- **Scope admin** – staff member who registers an app on the dashboard (role `creator`); may add up to 20 co-admins by
  Uni ID or e-mail address (role `admin`).
- **Scope** – one registered app, public ID `<slug>-<6 random chars>`; settings, quotas, join code.
- **Vault** – the encrypted data of one user and the people they share it with. Self-certifying ID (§5.6).
- **Slot** – one access path into a vault: kind (`passphrase`, `invite`, `escrow`), role (`owner`, `write`,
  `read`), public **access ID** (96 random bits plus 4 check bits, Crockford base32, shown as `XXXX-XXXX-XXXX-XXXX-XXXX`),
  own key pairs.
- **Record** – one encrypted value under an app-chosen name; the server only sees an HMAC-derived record ID.
- **Access sheet** – printable page created with the vault: scope, access ID, **emergency code** (the "recovery code" of the protocol), escrow notice.

## 4. Network and browser facts (tested)

- `file://` pages can `fetch()` HTTPS APIs and are secure contexts (`crypto.subtle` available). Verified by hand in
  Chrome 158 with a preflighted `PUT` (`Authorization`, `If-Match`, binary body; server saw `Origin: null`).
- Automated since then (`client/test/integration.spec.mjs`, `client/test/docs.spec.mjs`): `file://` pages in Playwright
  Chromium, Firefox and WebKit load the real bundle from disk and from the server's `/datastore/client/` with SRI, run
  preflighted requests, Argon2id (WebAssembly) under the recommended CSP, and the `onerror` fallback when the hash does not
  match. Not tested: real Safari, Edge, Electron.
- Pwned Passwords is asked by the datastore server, not by the browser: outbound HTTPS to `api.pwnedpasswords.com:443` with the `Add-Padding` header. The browser only calls the datastore's own `api/v1/pwned/<prefix>`. Without that outbound connection the endpoint answers `503` and the library checks locally only.
- Our server answers `Access-Control-Allow-Origin: *` (never `null`), no credentials; exposes `ETag, Retry-After,
  WDS-Commit`; preflight allows `Authorization, Content-Type, If-Match, If-None-Match, WDS-Commit` and `GET, PUT, POST,
  DELETE`; `Access-Control-Max-Age: 600`. The client script is served with `Access-Control-Allow-Origin: *` and
  `Cross-Origin-Resource-Policy: cross-origin` so SRI works cross-origin.
- CORS is not a security boundary here; tokens, signatures and encryption are.
- Chrome gives all `file://` pages one shared origin: anything an app stores in localStorage/IndexedDB is readable by
  every other local HTML file; Firefox and Safari do not keep `file://` storage reliably. The library stores only
  non-secret data there (§8.4) and never keys.
- The server has a public address and name, so Chrome's Local Network Access prompts do not apply.

## 5. Cryptography

WebCrypto only (AES-256-GCM, HKDF-SHA-256, HMAC-SHA-256, ECDH and ECDSA on P-256, SHA-256), plus Argon2id from the
vendored hash-wasm 4.13.0 build inside the client library (§8.6). No home-made primitives.

### 5.1 Keys per vault

```
Per slot
  passphrase ─Argon2id(salt, params)─► KEK (32 B)
      ├ HKDF "wds1/slot-wrap" ► K_wrap   decrypts the slot's private keys
      └ HKDF "wds1/slot-auth" ► token    bearer token; server stores SHA-256(token)
  slot private keys (wrapped under K_wrap, stored on server):
      E_slot  ECDH P-256  – receives keyring entries
      S_slot  ECDSA P-256 – every slot: signs its own key renewals; owner/escrow: also roster versions
  the wrapped blob's AAD binds scope, vault ID, access ID, salt and Argon2 parameters

Per vault
  VMK_e   content key of epoch e (32 B random)  ─HKDF "wds1/record-enc"     ► K_enc    (AES-GCM for records)
                                                ─HKDF "wds1/check/vmk"      ► C_e      (roster commitment)
  NK      name key (32 B random, never rotated) ─HKDF "wds1/record-id"      ► K_id     (HMAC for record IDs)
                                                ─HKDF "wds1/history-commit" ► K_commit (history commitments, §5.5)
                                                ─HKDF "wds1/local-state"    ► K_state  (local rollback state, §5.5)
                                                ─HKDF "wds1/check/nk"       ► C_nk     (roster commitment)
  keyring entry per slot = ECIES(E_slot.pub, {VMK of all live epochs, NK}), AAD binds scope, vault, slot,
                           roster version and the recipient's E.pub
  roster = slots with public keys and roles + key commitments (§5.6), hash-chained, signed by an owner slot
```

ECIES here means: ephemeral P-256 key, ECDH, HKDF-SHA-256 (salt `eph.pub ‖ recipient.pub`, info `wds1/ecies`),
AES-256-GCM. Invite slots get the key that wraps their private keys (and their token) from HKDF over the random 17-byte
invite secret instead of Argon2id; escrow is a slot whose public keys are the
pinned faculty keys (§5.9).

Consequences:

- The wrapped private keys are only released after the token is presented, so knowing an access ID is not enough to
  download material for guessing. The server itself can guess offline (§5.2).
- Owners never hold other members' secrets. Revocation and invites only need members' **public** keys from the signed
  roster.
- The name key is not rotated, so record IDs, history and conflict detection survive revocations. A revoked member
  knowing name-to-ID mappings learns nothing useful: they have no server access any more.

### 5.2 Argon2id

- Parameters: m = 64 MiB, t = 3, p = 1, 32-byte output, 16-byte random salt per slot.
- The client accepts parameters only between its built-in floor (= defaults) and a ceiling (m ≤ 256 MiB, t ≤ 10).
- Salt, parameters and access ID are bound into the AAD of the slot's wrapped-key blob, so a server that hands out a
  different salt or weaker parameters produces a blob that does not decrypt. No trust-on-first-use state in the
  browser (localStorage on `file://` is shared with every local file in Chrome and not kept in Firefox/Safari).
- Passphrases are normalised to Unicode NFC before Argon2id. Target unlock time on faculty hardware: under 2 s. The
  defaults have not been measured on faculty hardware yet (§16); the dialog paints a "deriving your key" line first because
  Argon2id blocks the page for about a second. Because the floor equals the defaults, a later library can only raise them.
- Because the server can attack passphrases offline, passphrase quality is the main defence against a server
  compromise; the user guide says so.

### 5.3 Passphrase rules

- Own passphrase (decision): at least 12 characters, a refused list of very common German and English passwords, a
  guessing estimate (below 40 bits refused; below 48 bits refused as well when no breach check could be made) and a breach check. The exact rules are in §8.5.
- Breach check: SHA-1 of the passphrase; the browser sends the first 5 hex characters to `GET <service>api/v1/pwned/<prefix>` of the datastore server,
  which asks `https://api.pwnedpasswords.com/range/<prefix>` with `Add-Padding: true` on its behalf (answers cached in memory for 24 h, rate limit per client, the prefix never logged, `503` when the service is unreachable);
  the browser compares suffixes locally; a hit blocks the passphrase. Only on submit, never while typing. If the check is unavailable (any status but 200, network error, timeout),
  warn and apply the stricter local limit of 48 bits. Privacy: the service (USA) sees the server's address and the prefix, never the passphrase or the person's IP address; the browser talks to the datastore only.
- Never through our backend: our server also holds salts and wrapped keys, and the 20-bit SHA-1 prefix would let it
  discard about 99.9999 % of guesses with a cheap hash before running Argon2id.

### 5.4 Envelope `WDS1`

```
offset  size  field
0       4     magic "WDS1"
4       1     type   0x01 record · 0x02 slot private keys · 0x03 keyring entry (ECIES) · 0x04 reserved
5       1     flags  must be 0
6       4     key epoch (uint32 BE; the record's epoch for 0x01, 0 for every other type)
10      …     0x01, 0x02: nonce (12) ‖ AES-256-GCM ciphertext and tag (n+16)
              0x03:       eph.pub (65, uncompressed P-256) ‖ nonce (12) ‖ ciphertext and tag (n+16)
```

- The 10 header bytes start every AAD, so magic, type, flags and epoch are authenticated (PROTOCOL 4.2).
- Type `0x04` is reserved: rosters are not envelopes but signed plaintext JSON (§5.6).
- Length bounds: records 38 bytes up to the scope's `max_envelope_bytes` for writes, and up to the ceiling bound of
  26 738 726 bytes for reads and rekey (so lowering a limit never makes stored data unreadable, §8.3); slot blobs 38–4096;
  keyring entries 103–16 384.

Record plaintext: `u32 header length ‖ JSON header ‖ body ‖ zero padding`. The header (at most 2048 bytes, sorted keys)
holds `n` (record name), `k` (`"json"` or `"bytes"`), `l` (body length), `t` (client time, Unix milliseconds) and,
for `bytes`, optionally `m` (MIME type). For `json` the body is UTF-8 JSON; for `bytes` it is the raw bytes (no base64).
Readers check the name, the lengths and that every padding byte is zero. Padmé padding (`padme(4 + header + body)`) keeps
size overhead at most about 12 %. Size limits are defined on the plaintext value; the server's byte limit is derived from
it: `max_envelope_bytes = padme(4 + 2048 + max_value_bytes) + 38`.

### 5.5 Associated data and rollback

Record AAD: the 10 header bytes (magic, type, flags, epoch) `‖ lp(scope_id) ‖ lp(vault_id) ‖ lp(record_id) ‖ lp(u32(version))`
(`lp` = 4-byte length prefix, PROTOCOL 4.2).

- A write with `If-Match: "7"` must create version 8, the client puts 8 into the AAD, and the server stores exactly 8.
  Version numbers per record ID are never reused: after a delete (tombstone) the counter continues.
- On every read the client checks that the server-reported version equals the AAD version (else `IntegrityError`).
- The client keeps rollback state per access ID in localStorage (`wds:<scope>:<access_id>:state`): the roster head hash
  and version, the highest epoch, and the highest version seen per record, MAC'd with `K_state` (derived from NK) so other
  local files cannot forge it. The
  MACed state names scope, vault, access ID and slot ID, so a blob copied from another member or vault is refused. The MAC
  is not a freshness proof: code that can write this origin's localStorage (on `file://` pages every local file shares one
  origin in Chrome) can put back an older genuine state of the same slot, which lowers the pin. §2 states this.
  Missing or invalid state counts as "new device" (visible notice). On a new device the protection starts from
  zero: a server that serves an old roster head plus old keyring entries could then make new writes readable by a
  member revoked after that head. §2 states this.
- Keyring entries bind vault, slot, roster version and epochs. The client uses a key from a keyring entry only if it
  matches the commitment for that epoch in the verified roster (§5.6); anyone can create an ECIES entry, so this check
  is what stops a forged entry. The client refuses an epoch lower than the highest it has seen.
- **History integrity:** with the write of each version the client sends an immutable commitment
  `HMAC(K_commit, lp(record_id) ‖ lp(u32(version)) ‖ lp(SHA-256(padded plaintext)))` (`K_commit` from NK) in the
  `WDS-Commit` header. The server stores it per version and never changes it, also not on rekey; readers verify it, and the
  owner's client verifies it again before re-encrypting a blob. Tombstones have no commitment.
  An owner or the server rewriting "version 3" during rekey is detected.
- **Restore and pins.** A restored value is a new version (`If-Match` on the current one), encrypted for the new version number, so
  pins only move forward and other devices see an ordinary change; the state before the restore stays in the history (a restore can be undone while those versions exist).
- `list` responses and 404s are not authenticated: the server can hide records. Accepted (§2).

### 5.6 Vault identity and signed roster

- On creation the founder's client generates the owner slot's `S` key pair; **vault ID = base32(SHA-256(S_owner.pub))[:26]**.
  The vault ID is also stored inside every slot's wrapped blob and printed on the access sheet, so a client
  starting from an access ID learns the vault ID from authenticated data, not from the server.
- A roster version is `{"body": …, "sig": …}` with a canonical-JSON body (`type`, `v`, `scope`, `vault`, `version`,
  `prev` = hash of the previous body, `epoch`, `commit`, `slots`, `signer`, `time`); the roster hash is
  SHA-256 of the canonical body, the signature is ECDSA P-256 over it (PROTOCOL 6.1).
  Commitments: `C_e = HKDF(VMK_e, "wds1/check/vmk")` for every live epoch and `C_nk = HKDF(NK, "wds1/check/nk")`.
- Version 1 is signed by the founder key matching the vault ID. Every later version is signed by a slot that has role
  `owner` in the previous version: the founder, an owner the faculty added during a recovery (once it has redeemed its
  invite, it signs its own versions, for example to adopt its new keys or to revoke the founder, §5.7), or the escrow slot.
  Escrow-signed versions are accepted only through the operator's recovery completion and may only add one owner invite
  (§5.9). The server checks structure and allowed changes but never verifies signatures; clients verify the whole chain
  (rosters are small), with the rules of PROTOCOL 6.2/6.3 and a few stricter ones, and pin the head hash.
- `POST /vaults/{v}/roster` is compare-and-swap on the previous version's hash, so two owner sessions cannot fork it.
- Growth is bounded: at most 64 slots and 64 KiB per version; per vault at most 1000 ordinary versions, and *protective*
  versions (removing a slot, dropping an epoch, adopting a renewal, switching escrow) up to 1100; the bytes of all versions
  are capped at 16 MB (2^20 bytes each) and count toward the vault and scope quotas, but protective versions are never refused for quota.
- Server and clients reject a roster without a slot for the pinned escrow keys. The content of the escrow keyring entry
  cannot be verified by anyone except the escrow holder; documented.
- The roster lists, per slot: slot ID, kind (`passphrase`, `invite`, `escrow`), role, `E.pub`, `S.pub` and the invite
  expiry (`expires`, `null` for other kinds). Access IDs are deliberately **not** in the roster, so members cannot see
  each other's access IDs; the binding access ID → slot comes from the slot's own wrapped blob (AAD and plaintext). The
  server's view of each slot (used, redeemed, expired, pending renewal) comes unsigned next to the roster.
- When an owner encrypts new keyring entries (invite, revocation, re-encryption), it uses public keys only from the
  verified roster. The server therefore cannot slip in a key of its own.

### 5.7 Roles

- `owner` (founder, escrow, and an owner added by the faculty during a recovery): everything, including signing rosters, inviting, revoking, deleting the vault.
- `write`: read and write records. `read`: read records.
- Read-only is enforced by the server (token → slot → role). A read member holds the content key and could produce
  valid ciphertext if the server colluded; documented as a limitation.
- v1 has exactly one human owner (the founder) plus escrow. Invites are `write` or `read` only. This avoids
  owner-versus-owner attacks (an invited owner evicting the founder). Owner transfer happens only via recovery (§5.9),
  which is the only way a second human owner appears.
- **Who may revoke an owner slot** (decision, resolves the conflict with §5.9 step 4): an owner may revoke an owner slot that
  the faculty added (the clients derive "added by escrow" from the signed chain, §5.9), and an owner that the faculty added
  may revoke any other owner slot, so a user who recovers after losing a device can cut off the old credential and a founder
  can evict an owner they did not expect. Nobody can revoke the escrow slot or their own slot, and two owners that were
  never added by escrow do not exist. Revoking an owner slot is a revocation like any other: new epoch, new keyring
  entries, re-encryption (§5.8). Each owner's keys change only by that owner: another owner's key renewal is never signed in
  by someone else (PROTOCOL 6.3: the owner's own roster version, or none). Stated residual risk: someone who holds a stolen
  access sheet and starts a recovery becomes an owner after the waiting period and can revoke the founder if the founder
  neither cancels nor acknowledges in time; the 72-hour period and the notice at unlock are the protection.

### 5.8 Invites, revocation, re-encryption

**Invite**

1. Owner client creates an invite slot: fresh `E` and `S` key pairs, a random access ID and a random 17-byte (136-bit)
   invite secret; `K_wrap` and the token come from HKDF over the secret. It adds the slot to a new signed roster version
   and uploads it with keyring entries for every slot and the invite's server material (`new_slots`).
2. Invite code: the access ID (20 symbols) followed by the secret (28 symbols), 48 Crockford base32 symbols with check
   bits, shown in 12 groups of 4. Expiry: the share dialog creates invites valid for 2 days (in a sandbox: until the nightly wipe); the library accepts 1 hour
   to 14 days (`createInvite({expiresIn})`); the server accepts any expiry up to 15 days ahead of its own clock (the owner
   invites of `wds-recover` default to 72 hours). An invite cannot be extended. The dialog recommends handing the code over
   in person or through a channel other than the one the app's data is about.
3. Redeeming: the recipient enters the code and a passphrase; the client re-wraps the slot's private keys under the
   passphrase-derived key and replaces token hash, salt and parameters (`POST /slots/{id}/redeem`). The roster marks
   the slot redeemed at the next owner unlock, and owners see "Invite … was redeemed on …" with a revoke button.
   Unredeemed invites expire: the token is dead at once (`410 invite_expired`), and the share dialog shows "Invite expired".
   The slot stays in the roster until an owner unlocks: the owner's maintenance (`maintain()`, run by the library after
   every owner unlock) removes all unredeemed, expired `write` and `read` invites in one version, without a new epoch if
   none of them was used, as a revocation (below) if one was. Expired owner invites from a recovery are left alone.
   Decision: the server cannot remove them, because every roster version needs an owner's signature that clients verify
   (PROTOCOL 6.3, "Expired invites"); it never removes expired invites by itself.
   **Cancelling an invite:** an invite nobody has used is simply removed from the roster. Any request with the invite token
   marks it used, and the response already holds the keyring entry (VMK, NK) for whoever has the secret, so a used invite can
   only be withdrawn like a member: by a revocation. The share dialog offers "Cancel invite" only for unused invites and
   "Revoke" (with the revocation confirmation) otherwise; the library's `cancelInvite` falls back to the revocation itself.

Key renewal is automatic at redemption: the redeeming client creates new `E`/`S` key pairs and submits them in a
renewal statement signed with the slot's previous `S` key (the invite's). The owner's client verifies that signature
against the roster before signing the new keys in and re-encrypting the member's entry; until then the member uses the
invite keys. This closes the window in which an intercepted invite code plus a database copy would decrypt future
epochs, and the server cannot substitute keys (it has no `S` private key). There is no manual renewal (round J). Passphrase changes only re-wrap.

**Revocation (owner)**

1. One atomic call (`POST /vaults/{v}/roster`, compare-and-swap; there is no separate revocation endpoint): a signed roster
   version without the slot(s), epoch e+1 with a fresh VMK and its commitment, and new keyring entries for all remaining
   slots including escrow (containing the VMKs of all live epochs). The server marks the removed slots revoked: token
   hash and wrapped blob are wiped, the row stays so that access IDs and slot IDs are never reused. From this moment the
   revoked token answers `401 revoked` and the server accepts record writes only under epoch e+1.
2. Re-encryption: the owner client re-encrypts every current record **and every history version** still under an epoch
   ≤ e, in place, via `PUT …/versions/{n}/rekey` (version numbers and history unchanged; no new history entries,
   no extra space). Each rekey carries `If-Match` on the old blob's epoch, so two sessions resuming at once cannot
   clobber each other, and the immutable history commitments (§5.5) make content changes detectable. The server
   reports how many blobs still use old epochs (`remaining` in the rekey list, `old_epoch_blobs` in usage, a column on the
   dashboard); the share dialog shows a progress bar. Rekey writes are allowed in read-only mode and in a suspended scope
   (§10.1).
3. If the tab closes, nothing is lost: the new keys are already on the server; after the next owner unlock the library
   resumes the re-encryption (`status().rekeyPending`, `resumeRekey()`, with a progress notice). Readers accept all epochs
   present in their keyring entry.
4. When the client's own listing shows no blob under an old epoch (it does not trust the server's count), the owner posts
   a further roster version that drops the old epochs' commitments, with keyring entries without their keys (the server
   answers `409 epoch_in_use` while a blob still uses one).
5. Clients with an open session whose write is rejected for a stale epoch get `409 epoch_changed`; the library reloads
   roster and keyring and retries once.

Remnants: old-epoch ciphertext can survive in backups (2 local copies on the backup disk, plus the virtual-machine backup jobs, §12) for their retention period;
SQLite runs with `PRAGMA secure_delete=ON` so freed pages are overwritten. §2 states the backup window.

### 5.9 Escrow

- Escrow keys: one ECDH P-256 and one ECDSA P-256 key pair (a *set*, key ID = `b64u(SHA-256(E.pub ‖ S.pub))`), plus a
  **spare** set, generated offline on the operator's laptop with `tools/wds-keygen.mjs` (WebCrypto only, one set per call,
  `--label current|spare --out <dir>`, private file mode 0600, never overwrites). Current private keys only in KeePassXC
  (decision: one share, no splitting); the spare in a separate KeePassXC database on an offline medium, so one leak does
  not take both. The production sets exist (current `jPpQPgYBsi1_jbhpXomvO_qDGg6B_oqL8t8qCEU7AAg`, spare
  `tVvmpc-8Du0iPnpniKhKa3vmXgL4uJ0atqDP6dOY1ic`); their public keys are in the server configuration (the deployment
  configuration), their IDs in `client/escrow-pins.json`, from which `build.mjs` pins them in the bundle.
- Compromise of an escrow signing key affects every deployed app, because libraries are immutable: the attacker
  together with the server can sign roster versions. Response: switch to the spare, publish a library version that pins
  the spare and a new key and lists the old current key as **retired** (below), and the advisory banner (§8.3) tells users of
  old apps to ask for an update.
- The library pins the SHA-256 of both current and spare public keys. Vault creation adds an escrow slot with the
  current keys; if the server offers keys that are not pinned, the client refuses. Switching to the spare needs no
  library update; a later key pair comes with a new library version, and old vaults are moved over when an owner
  unlocks them.
- **Retired escrow keys** (implemented in `wds-core.js`, `build.mjs`): a library lists the IDs of earlier pinned key sets that were
  retired, each with a retirement time (`until`). The pin is enforced where it matters and relaxed for history:
  - Every roster version of a chain must name an escrow set that is pinned (current or spare) or retired; any other set is
    refused. So a library that drops an old key still opens vaults created under it, including vaults already moved.
  - A version signed by a retired escrow key (a recovery) counts only if its `time` is not after `until`. Residual risk: `time` is
    chosen by the signer, so a leaked retired key plus a colluding server can backdate a version on a vault that was never
    opened since the retirement and whose head still names the retired set, on a device that has not pinned a newer head; the
    pinned head (§5.5) protects every device that has opened the vault before.
  - **Migration:** when the head names a retired set, members open the vault as before (status `escrowRetired`), and an owner's
    `maintain()` writes an owner-signed roster version that switches the escrow slot to the current pinned set the server offers
    (PROTOCOL 6.3 (c)); an escrow-signed version never changes existing slots. Until then the client refuses every roster edit
    (`escrow_retired`) so no keyring entry is encrypted to a retired key. If the recovery notice is still unacknowledged, the
    migration waits for it.
  - Both lists are fixed by the build. A build that has pins ignores the `escrowPins` and `retiredEscrow` options (tests only).
- The escrow slot has no token and is never used online by clients.

**Recovery procedure (manual, logged)**

1. The user asks the operator. Normal case: they still have the access sheet with the **emergency code** (the recovery code of the protocol; 17 random bytes =
   136 bits, 28 symbols; its SHA-256 is stored per vault at creation). Because the sheet is a bearer credential, even a correct code starts a
   **72-hour waiting period** during which the founder sees "A recovery of this vault was requested – cancel?" on
   unlock; the access sheet tells users to keep it apart from their device.
2. Without the emergency code there is no recovery (slots are anonymous; there is nothing to
   verify a claim against). There is no recovery contact and no faster or slower alternative path.
3. The operator runs `wds-recover` on their laptop (never on the server): fetch escrow keyring entry and roster with
   an operator API token, decrypt with the escrow key from KeePassXC, add a new owner invite slot to a roster version
   signed with the escrow signing key, hand the invite code to the user. `tools/wds-recover.mjs` has the subcommands
   `start` (vault ID; the emergency code is asked for or read from stdin, not taken from the argument list), `status`, `cancel` and `complete` (`--escrow-key <private key file of
   wds-keygen>`, read and never stored). `complete` verifies the roster chain and the keyring entry against the signed commitments,
   builds the escrow-signed version with exactly one added owner invite, runs the client's chain verifier over the result before
   uploading, and prints the invite code. Options: `--expires-in-hours` (default 72, at most 359, because the server accepts
   at most 15 days), `--dry-run`, `--yes`, `--json`, `--base` (https only, localhost excepted), `--token-file` (default
   `~/.config/wiai-datastore/operator-token`). All cryptography comes from `client/src/wds-core.js`; the tool writes no file
   and never prints the token or the key. Exit codes: 0 done, 1 failed, 2 usage error or waiting period not over. Tested end
   to end against the real server in `tools/test/recover.test.mjs`.
4. The old owner slot is **not** revoked automatically; the user can revoke it after regaining access (rule in §5.7: an
   owner added by the faculty may revoke the other owner slots, and the founder may revoke an owner the faculty added).
5. Every operator call is audited, failed ones too (`<action>_failed`), with scope and vault but no IP address; the entries
   appear in the scope's audit list for the scope admins and on the operator page (recovery requests and recovery audit).
   The "recovered by the faculty" notice is derived by clients from
   the roster chain (a version signed by the escrow key), not from a server flag, so it cannot be suppressed. Before a
   client encrypts anything to a slot that escrow added, the founder (if they still have access) must acknowledge it. The
   acknowledgement is remembered per access ID and slot in localStorage (not secret), so the modal appears once per added slot
   and device, while the library refuses roster edits in every new session until it knows the notice was confirmed.

## 6. Authentication, authorisation, rate limits

| Actor | Credential | Transport |
|---|---|---|
| App user | Per-slot token derived from passphrase (or invite secret) | `Authorization: Bearer wds1.<access_id>.<token>` |
| Scope admin, operator (dashboard) | login.psi session | Cookie `__Host-wds_session` (`Path=/; Secure; HttpOnly; SameSite=Strict`) |
| Operator tools | API token `wdsop.<random>`; the server configuration holds only its SHA-256 (`[operator] token_hashes`, from the deployment configuration; a hash is not secret, so no vault) | `Authorization: Bearer wdsop.…` |

- `__Host-` cookie with `Path=/` because a path is not a security boundary within an origin. The whole origin
  `wiai.uni-bamberg.de` belongs to the trusted base: today it only serves the static faculty report draft; anything
  deployed there later can act with the dashboard session. Dashboard forms carry a per-session CSRF token, requests that
  the browser marks as cross-site (`Sec-Fetch-Site`) or that carry a foreign `Origin` are refused, and dashboard pages
  have a nonce-based CSP. The API never reads the cookie.
- login.psi: `next` targets must be paths below `/datastore/` (not the login routes or the API; as `ziel()` in
  psi-web-comments); the nonce cookie `__Host-wds_login` holds `<time>.<random>` and is valid for ten minutes and one
  response (§10).
- Staff rule: `email` ends with `@uni-bamberg.de` (not a subdomain like `stud.`) **and** no `matriculation_number`
  in the login.psi response. Operators are listed by Uni ID or e-mail in `[dashboard] operators` (from Ansible).
- Rate limits: requests with a correct token are never throttled; the token hash is checked first. Only
  authentication failures count: 60 per IP per minute and 10 per access ID per minute from the same IP (so a stranger
  cannot exhaust a victim's budget from elsewhere). Vault creation per IP 30 per hour (eduroam and NAT). IPv6 clients
  count per /64. Lookups of existing access IDs on `/slots/{id}/kdf` are never throttled or counted. While an IP is over
  its budget, even a correct join code or emergency code from it is refused with `429`. Client IPs from
  `X-Forwarded-For` trusted from the reverse proxy only (`--forwarded-allow-ips` set to its address in production; the default is
  `127.0.0.1`). `409`, `412` and other non-authentication errors never count. Limits are configurable
  (`[ratelimit]`).
- Token check happens before the request body is read: authentication, state and role checks run before the body is
  read, and the compare-and-swap then runs in one `BEGIN IMMEDIATE` transaction that re-verifies the slot.
- Enrollment: the `join code` (users type a code the scope admin hands out, not embedded in the
  app; 8 Crockford symbols, rotatable on the dashboard) for every scope; only the sandbox is open (derived, not stored; bounded by "max vaults"). To stop new vaults the admin rotates the code or the operator pauses the app. Vaults without any
  record 7 days after creation are purged.

## 7. HTTP API v1

Base `https://wiai.uni-bamberg.de/datastore/api/v1`. JSON unless noted; binary bodies `application/octet-stream`.
Errors: `{"error": "<code>", "message": "<English text>"}`.

### 7.1 Without token

| Method + path | Purpose |
|---|---|
| `GET /scopes/{scope}` | Name, status, enrollment (`join_code`, `open` only in the sandbox), read-only flag, public limits, Argon2 defaults, escrow public keys (current, spare), library version (`latest`, `deprecated`), privacy URL. |
| `GET /slots/{access_id}/kdf` | Salt and Argon2 parameters (404 for unknown IDs). |
| `POST /scopes/{scope}/vaults` | Create vault: roster v1, owner slot, escrow slot, keyring entries, recovery-code hash, join code if required (not in the sandbox). |

`GET /datastore/healthz` answers `{"status":"ok","read_only":bool}` (outside the API base).

### 7.2 With token

| Method + path | Role | Purpose |
|---|---|---|
| `GET /slots/{access_id}` | any | Own wrapped private keys and keyring entry, vault ID. |
| `PUT /slots/{access_id}` | any | Change passphrase (new salt, params, token hash, wrapped keys); `If-Match` on slot version. |
| `POST /slots/{access_id}/redeem` | invite | Turn an invite into a passphrase slot. An unredeemed invite token may only read its own slot and the roster and redeem; everywhere else it is `403` (PROTOCOL.md 8.2). |
| `GET /vaults/{v}/roster` | any | All roster versions (or since a given version). |
| `POST /vaults/{v}/roster` | owner | New signed roster version + keyring entries (invite, key renewal, role change, escrow move, **revocation** = epoch + 1 with slots removed); compare-and-swap on the previous hash. There is no separate revocation endpoint (PROTOCOL.md 6.3). |
| `GET /vaults/{v}/rekey` | owner | Blobs still under old epochs (paged). |
| `PUT /vaults/{v}/records/{rid}/versions/{n}/rekey` | owner | Replace one blob with the same version under the current epoch. |
| `GET /vaults/{v}/records` | any | List (paged, `after`, `limit` ≤ 1000): record ID, version, padded size, updated, epoch; tombstones included. |
| `GET /vaults/{v}/records/{rid}` | any | Current version, `ETag: "n"`. |
| `PUT /vaults/{v}/records/{rid}` | write | Needs `If-Match: "n"` or `If-None-Match: *`. |
| `DELETE /vaults/{v}/records/{rid}` | write | Needs `If-Match`; tombstone in history. |
| `GET /vaults/{v}/records/{rid}/versions[/{n}]` | any | History. |
| `DELETE /vaults/{v}/records/{rid}/versions` | owner | Purge history of a record (frees quota). |
| `DELETE /vaults/{v}/recovery` | owner | Cancel a pending recovery (the founder's notice, §5.9). |
| `DELETE /vaults/{v}` | owner | Delete vault (soft, purged after 30 days). |
| `GET /vaults/{v}/states[?day=…]` | owner | Days with changes (last 30 completed Berlin days), or per record the version that was current at the end of a day (paged). Read-only and suspended scopes allowed; PROTOCOL 8.5. |
| `GET /vaults/{v}/usage` | any | Bytes used (record envelopes), records, versions, blobs under old epochs, read-only flag, limits. |

Operator API (token hash in the configuration from Ansible, PROTOCOL.md 9): `POST /admin/scopes`, `PATCH /admin/scopes/{scope}` (suspend, join code, name,
limits), `GET /admin/vaults/{v}`, `POST`/`DELETE /admin/vaults/{v}/recovery` (emergency-code proof, 72 hours), `GET /admin/vaults/{v}/escrow` (only when the waiting period is over), `POST /admin/vaults/{v}/recovery/complete`.
Every call is audited, failed ones too.

### 7.3 Conflicts

- `PUT`/`DELETE` without precondition → `428`. Outdated `If-Match` or `If-None-Match: *` on an existing record →
  `412` with the current version number in the body; the client then fetches "theirs".
- Compare-and-swap inside one SQLite `BEGIN IMMEDIATE` transaction.
- No server-side force flag: "overwrite anyway" in the client means re-reading the current version and writing with
  `If-Match` on it, so the overwritten state is always in history.
- History depth: last N versions, but versions younger than 10 minutes are not dropped by count (a burst of saves
  cannot wipe all history); they count against the quota.

### 7.4 Envelope checks on every write

Content type; magic `WDS1`; type valid for the endpoint; flags 0; epoch equals the vault's current epoch (records,
rekey); version in path matches the expected next version; length ≥ 38; size ≤ derived limit (rekey: the ceiling bound
and exactly the stored blob's length); a well-formed `WDS-Commit` header (32 bytes) on record writes. No entropy heuristics:
they misfire on valid ciphertext (random data contains NUL bytes about 0.4 % of the time), and accidental plaintext
cannot carry a valid header and epoch anyway because only the library produces them.

## 8. Client library `wds-<version>.js`

One classic script file (ES2020) built from the vendored hash-wasm Argon2id build, `wds-core.js` and `wds-ui.js` (§8.6).
Current version: 1.0.0, released and frozen in round K (SRI
`sha384-g3jeMjSG9xSOQFOmqsMjPx7D/QJARnaP4loW19dlL1ulkk1B0rVvUpf/cm7m1Kto`, `client/dist/hashes.json` `"frozen": true`). Served at `https://wiai.uni-bamberg.de/datastore/client/wds-<version>.js` and
`…/wds-<version>.js.sri` (immutable, `Cache-Control: public, max-age=31536000, immutable`, `Access-Control-Allow-Origin: *`,
`Cross-Origin-Resource-Policy: cross-origin`). Apps include exactly:

```html
<script src="https://wiai.uni-bamberg.de/datastore/client/wds-1.0.0.js"
        integrity="sha384-…" crossorigin="anonymous"></script>
```

The dashboard shows this line ready to copy (taken from `client/dist/hashes.json` next to the server). Because SRI defends
against this very server, the hashes are also published in this repository (`client/dist/hashes.json`), and `wds-verify`
checks the tag against that file. The tag in the developer documentation (`{{script_tag}}`, filled in at request time)
adds an `onerror` fallback that shows "Storage service unreachable" instead of a blank page. The message may be in the language of the app;
the code of the handler stays as documented (wds-verify: the exact handler passes, a translated message is info, a missing or other handler warns).

### 8.1 API (the only thing app code uses)

Implemented in `client/src/wds-ui.js` on top of `wds-core.js` (the protocol client, no UI). Round I reduced it to the names below; what an app can do
by itself (sorting, files, drafts, reloading its own lists) is a recipe in `docs/site/integration.md`, not a library feature.

```js
const store = WDS.connect({ scope: "notenrechner-k7m2a9" });   // option: baseUrl
// (escrowPins / retiredEscrow exist for tests only: a library build with pinned escrow keys ignores them)
await store.unlock();                       // dialog: create vault / unlock / redeem invite; resolves when unlocked
store.status();                             // { unlocked, role: "owner" | "write" | "read", sandbox }; <html data-wds-role="..."> while unlocked
await store.get("settings");                // JSON value, or a Blob (stored MIME type kept) for byte records; undefined when missing; asks the server every time
await store.set("settings", obj);           // conflict-safe; { name, version, size, resolution, value?, deleted? }
await store.set("files/report.pdf", blob, { mime });   // Blob/File/ArrayBuffer/Uint8Array -> stored as bytes
await store.remove("settings");             // { name, deleted, resolution: "deleted" | "absent" | "mine" | "theirs", value? }; stops the autosave handle of that name
const as = store.autosave("draft", () => state, { delayMs: 2000, onStatus });   // -> { changed, flush, stop }
const notes = store.collection("notes/", { meta: v => ({ title: v.title }) });  // §8.7
await notes.load(); notes.items(); await notes.get(id); await notes.getAll(); await notes.add(value); await notes.set(id, value); await notes.remove(id); notes.autosave(id, getState, opts);
store.onChange(({ names, remote }) => render());   // own writes (remote: false) and, on focus, what another device changed (remote: true)
store.onConflict(c => "mine" | "theirs" | { merged } | undefined);   // one handler; undefined = the library's dialog decides
await store.showHistory("settings");        // dialog: versions, preview, restore
await store.openVault();                    // the vault dialog (every role): members and invites (owner), own access, change passphrase, access sheet, export ZIP, lock
await store.lock();                         // saves what is pending (up to 8 s), then reloads the page
await store.migrateLocal({ id, indexedDB, localStorage, map });   // §8.5
```

- No method takes raw wire bytes; app code never calls `fetch` against the datastore; there is no way to switch off
  encryption. Record names starting with `.wds/` are reserved for the library (member labels, 8.5).
- Typed errors (`WDS.errors`): `ConflictError`, `OfflineError`, `QuotaError`, `AuthError`, `IntegrityError`, `VersionError` (plus `UsageError` for misuse).
  Offline with unsaved values: one dialog per offline episode offers the backup download (single file, or a ZIP with the last JSON values read) or a retry. Dialogs cannot be switched off.
- Writes to one record name are serialised, so rapid saves never conflict with themselves. `set()` returns `value` for the resolutions "theirs" and "merged".
- **Autosave** handles are unique per name: a second live handle for a name is a `UsageError` (start runs once per page). `flush()` never rejects and resolves with the final status;
  `getState` returning `undefined` writes nothing; `changed()` after `stop()` does nothing. `onStatus(status, info)`: `idle | dirty | saving | saved | error`; `info.error` on "error". A save that lost a conflict (the other version won) or was merged is `saved` and fires `onChange({ names: [name], remote: true })`: the one way the app learns that the open entry holds another text (round I; before, `info.value` and `info.resolution` said it too).
- **Lock = reload.** `store.lock()`, a revoked access and a cancelled or foreign re-unlock all end the same way: the library flushes pending autosaves and queued index changes (up to 8 s), then empties the page body and calls `location.reload()` (the unload guard is switched off for that reload; the empty body keeps Firefox from putting typed text back into the static fields of the reloaded page), so no data of the vault stays in the page. What does not run through `autosave` or a collection (a form with a Save button) is lost; the docs say so. If the flush fails (offline), a dialog offers
  "Download unsaved values (backup)" and "Lock anyway". A revoked member sees the dialog "Your access was removed" (with the backup button when something is unsaved) and then the page reloads. Expiry (the session ended, for example after a passphrase change elsewhere): the unlock dialog opens above the untouched page with the same access ID; cancelling it or unlocking another vault takes the end of the lock button (the backup dialog when something is unsaved, then the reload);
  on success of the same vault the pending writes go on from memory. There are no `onLock`/`onUnlock` hooks and no snapshots.
- **Change events.** `onChange` fires after the page's own successful writes (`remote: false`; collection items as `notes/<id>`) and after the focus check (window focus or tab visible again, at most every 15 s) found records or list entries changed elsewhere (`remote: true`); a merge of the list index that brings in items of another device fires it too. A write inside the handler loops. The library shows no "newer versions" notice: the version check catches every real overwrite and the app renders on the event.
- **Language** comes from `<html lang>` (`de*` German, otherwise English; without it `navigator.language`), read whenever a dialog or notice opens. German formal "Sie". Dialogs name a record by the `title` string of its collection entry when the list is loaded, otherwise "this entry" (never the raw name).
- **Dialogs** are themeable via CSS custom properties (`--wds-bg`, `--wds-fg`, `--wds-accent`, `--wds-font`, `--wds-radius`, …) and the `wds-` class prefix, no Shadow DOM, light and dark by `prefers-color-scheme`.
  Every dialog is a modal `<dialog>` opened with `showModal()`: it lives in the browser's top layer, so it opens above the modal dialogs of the app, the browser makes everything below it inert, draws the backdrop and returns the focus, and Escape closes only a dialog that has a close button. A dialog the app removes from the page is put back. The box is reset with `all: initial` so that app CSS for `dialog` cannot change it. Inside the box, `.wds-root *{all:revert}` (the first rule of the sheet) puts every element back to the browser's defaults, so rules of the page on bare elements (`button`, `p`, `body button`) do not reach the dialogs unless they carry `!important`; the library's own rules win over the reset. A page rule with a class, an attribute or a pseudo-class on a tag (`input[type=text]`) is stronger and excludes the library with `:not(:where(.wds-root *))`; that leaves out the descendants of `.wds-root`, and the dialog box, the badge and the notices are pinned with `!important` of their own. `tools/wds-verify` (`sandbox-label-css`) fails on page rules that hide library markup. Accessibility: labelled by the title, focus returns to the previous element, every input has a label, errors are `role="alert"`, a dialog that waits has `aria-busy="true"`, a dialog is never without a view (it opens as `loading`), a request that does not answer within 30 s (Client option `timeout`, 0 = none, +1 s per 10 KB of upload, three times as long to create or join a vault) fails with `OfflineError` code `timeout`; a write that got no answer is looked up before it is reported, and a dialog that cannot go on shows the view `error` with a `retry` button (`test/dialog-stress.spec.mjs`). The API offers no hook that hands over
  the passphrase. (The dialogs run in the app's JavaScript realm, so a malicious app could still read the input; this protects against careless code, not hostile code.)
- **Notices** are non-interactive status lines: one top-centre popover (`data-wds="notices"`, lines `data-wds-notice=<key>`) with `pointer-events: none` that disappears after about 6 s and is shown again above every new modal dialog. Whatever needs an answer is a dialog: offline with unsaved changes, revoked, a failed migration. Two notices that must not be missed are dialogs with one OK button and no reload (round I): a failed security check (`IntegrityError`, rollback; once per page; `data-wds-view="notice"`, `data-wds="notice-ok"`) and a redeemed invitation (shown once per invitation at unlock).
- **Sandbox**: a fixed corner badge (`data-wds="sandbox-badge"`, `pointer-events: none`, no page shift), the title prefix "Sandbox: " / "Testumgebung: " and a banner in every dialog (§17).

**Tool API (not for apps).** `store.vaultTool()` returns the bound object that the export and restore page uses: `exportAll`, `days`, `plan`, `run`, `undoInfo`, `undo`, `finishRekey`, `role`. It is not in llms.txt or integration.md, it may change between minor versions, and it goes through `ensureUnlocked()`; owner-only members throw `AuthError` `forbidden` for other roles. Underneath are Client methods of `WDSCore` (internals, like `resumeRekey`): `dayStates`, `planDayRestore`, `runDayRestore`, `undoDayRestore`.
A restore plan reads each differing record in the old and the current version (commitment checked), skips `.wds/` records and equal content, and refuses while a re-encryption is pending (`rekey_pending`), in read-only mode, in a suspended scope and when the target values together exceed the size of a vault (`restore_too_large`). Free space is not checked: day states fill a busy vault on purpose. The writes of a run carry `?keep_day=<day>` (PROTOCOL 5.3), so the day-state drops that make room for them spare the versions of that day and everything newer, in the vault being restored (a drop of other vaults' states in a full scope still happens). A record with no stored version of that day counts as "did not exist yet" when the server's `created` of the record is at or after the end of the day, and as unknown otherwise. A run writes the items, then the `.index` records, then the deletions, with `If-Match` on the version seen when planning: `412` is reported as "changed during the restore" and never forced. The undo log holds record IDs and versions only and is kept in localStorage (`wds:<scope>:<accessId>:restore-undo`). It is written entry by entry while the run goes on, and a run of the same day (a re-run after conflicts or a cut-off) continues it; a run of another day starts a new one. An undo removes each entry from the log as it is settled, so a cut-off undo goes on where it stopped and entries that failed for want of room stay for another try. The collection index `v` is not patched: it only makes the merge ignore older upserts, and entries restored with a lower `v` than later upserts are replaced by those (covered by a test).

### 8.2 Conflicts in the library

The library remembers the version of every record it read or wrote and sends it with `If-Match` (or `If-None-Match: *` for names it believes are new). A `set` on an existing record that this page has not read is therefore a conflict too (read it, show it, then save; blind replacing is the exception). The base of a save is the version this page last **read or wrote** (a map in the UI layer, not the core's `known`): a re-read of a record whose autosave handle holds unsaved text does not move it, so a `getAll` from an `onChange` handler cannot make the next autosave overwrite another member's text silently (round I; the first attempt of `writeRecord` passes that version as `base`, later attempts use what the conflict taught the core). After an autosave lost to the other version (`theirs`) the base stays: the editor still shows the old text, so its next save meets the other version again unless the app reloaded it (a `get` in the clean state). A button save does not get this protection: render lists from `items()` and do not `get` a record that a form shows from `onChange`.
On `412` it loads "theirs", decrypts it and calls the one handler registered with `store.onConflict(fn)` (one handler per page: a second call is a `UsageError`, `onConflict(null)` removes it; the same for `onChange`). `fn(c)` gets `c = { name, mine: { value, kind, mime, deleted }, theirs: { version, deleted, kind, mime, time, value } | null }` and returns `"mine"` (saved on top; theirs stays in the history), `"theirs"`, `{ merged: value }` or `undefined`.
A handler that returns nothing else, throws or rejects hands over to the **built-in dialog** ("Another device or person saved a newer version": keep theirs or keep mine; one line says the other version stays in the history), never to a thrown `ConflictError`. A conflict whose theirs equals mine is no conflict. The collection index merges itself (§8.7) and never reaches the handler. The internal retry bound stays.

### 8.3 Versions and compatibility

- Library URLs never change content. The server stays compatible with every published v1 library for **reads and
  exports**, forever; new features may require a newer library, but a server update never locks old apps out of
  their data. This holds for operator changes too: reads and re-encryption never depend on the scope's current
  `max_value_bytes` (they are bounded by the ceiling), and the operator API and the dashboard refuse to lower
  `max_value_bytes` below the largest value stored in the scope (PROTOCOL 7.1).
- **Export and restore tool** (`docs/site/export.html`): a standalone page that loads the library with the same SRI tag, unlocks any
  vault of any scope (scope ID and access ID typed in) and downloads everything decrypted as the
  ZIP of §8.5 – for apps whose author is gone – and, for the owner, puts the whole vault back to the end of one of the last
  30 days (§1, `vaultTool()` of §8.1; owner only, no partial restore, today cannot be restored). It needs the tool API of
  library 1.1.0; a page saved with 1.0.0 still exports. Restore is not in the vault dialog. Served at `/datastore/export/` and as a download
  (`/datastore/export/wds-export.html`) that also runs from `file://`; linked from `llms.txt`, the documentation index and
  the user guides. It decrypts in the browser; the server only serves the file.
- **Advisory banner:** `GET /scopes/{scope}` tells the library whether its version is deprecated; the library then
  shows a dismissible "this app uses an outdated storage library" notice. It never blocks.

### 8.4 What stays in the browser

localStorage (namespaced `wds:<scope>:<access ID>:`): access ID, the MAC'd rollback state (§5.5) and the list of slot IDs
whose redemption the owner has already seen (`seen`) and of recovered owner slots the user confirmed (`acked`). Nothing secret. Keys only in memory: the
slot wrapping key, K_commit, K_state and the record-ID key are non-extractable `CryptoKey`s; the NK, the VMKs (keyring building) and the private
scalars (re-wrapping) stay raw because the library has to export or rewrite them. No "remember my passphrase" in v1. The rollback state is MACed
but not fresh (§5.5). The production bundle has no `setRandom`, `setArgon2` or `internals` on `WDSCore`, runs the vendored hash-wasm in a private
scope and captures its Argon2id function once at load time (no global is read later, a page's own hash-wasm or AMD loader neither
interferes nor receives passphrases).


### 8.5 Dialogs, notices and what the library does on its own

- **Unlock dialog** (one dialog, several views): unlock (access ID, remembered per scope, passphrase), create vault (join
  code when the scope requires one, passphrase twice, the escrow notice of §5.9 and the privacy
  link), redeem invite. A pasted invite code in the ID field switches to "redeem"; an emergency code is recognised and refused.
  Argon2id blocks the page for about a second; the dialog paints a "deriving your key" line first.
- **Passphrase rules** (§5.3) are in `wds-ui.js`: at least 12 characters (code points); a refused list of very common
  passwords (exact, with look-alike digits and trailing digits stripped); a guessing estimate in bits built from the cheapest
  decomposition into literals, ~600 common English/German words and phrases ("ichliebedich", "meinschatz", club names and the like;
  umlauts also as ae/oe/ue, separators and digits ignored for the exact list), years, repeats, sequences and keyboard walks (below 40 bits
  is refused, the meter has five levels); then the breach check (the 5-character prefix to the datastore server, never during typing,
  only on submit). A hit blocks; an unreachable check is reported and does not block by itself. Without a breach check (the
  server answers anything but 200) the limit is 48 bits: a well-known passphrase
  would otherwise pass unseen.
- **Access sheet** after creating a vault (and a reduced one after redeeming an invite): access ID and emergency code,
  print (hidden iframe) and a standalone HTML download with the escrow notice; "Continue" stays disabled until the user confirms.
- **After unlock** the library runs `maintain()` (after the notices below, because an unacknowledged faculty recovery blocks owner
  roster edits) and then, as needed: a modal for a pending recovery request with "cancel" (`DELETE /vaults/{v}/recovery`); a modal for
  an owner access added by the faculty with "I know about this" (calls `acknowledgeRecovery()`); notices for a new device (or a
  reset local safety record), outdated library version, suspended scope, read-only server, redeemed invites (a dialog with OK) and, for owners, the automatic resumption of an interrupted re-encryption with progress (status lines, §8.1).
- **Vault dialog** (`store.openVault()`, every role, view `share`): people (you first, escrow last; role select, revoke, cancel invite; badges "New: invite redeemed" and "Added
  by the faculty"; owner slots get a revoke button only where §5.7 allows it, with a separate confirmation text), invite form (role, optional label; kept across refreshes) with the code in groups, own access (change passphrase with the same rules, show the access sheet again (without the emergency code), "Export everything (ZIP, unencrypted)" with a progress line, lock now). Revocation asks for confirmation, then shows a progress bar over the rekey loop; the
  dialog cannot be closed meanwhile. Members who are not owners see their own access, the access sheet, the export and lock.
- **Member labels** ("Anna") are kept in the vault as the encrypted record `.wds/labels` (slot ID → text); the export hides it.
  Only the owner's UI writes it, but the server and the library let every write member write any record, so labels are
  **unverified notes**: a malicious write member could swap labels. The share dialog therefore shows the first eight characters of the
  slot ID next to every member, says so under the list, and repeats the ID in the revoke confirmation. (Signing the labels with the
  owner's S key would make them verifiable; not done in v1.)
- **Export** (the button of the vault dialog; the logic is internal, `exportAll` is not public; the `/export/` page opens the same dialog): store-only ZIP written without a dependency; every record is a file (JSON records get `.json`, files without an ending get one that matches their MIME type, folders from
  `/` in names are kept, collisions get " (2)"), plus `wds-export.json` (name → file, kind, MIME, version, time, size) and `README.txt`.
  The export has to download every record once to learn its name, so it reads every record twice (open point: an
  encrypted index record would avoid it).
- **Taking over old local data** (`store.migrateLocal`, round I: about a third of the round F size). One call with `{ id, indexedDB: { db: [stores] }, localStorage: [keys or "prefix*"], map(old, ref) }`. The library reads the old browser storage (databases opened without creating them, only the named stores; localStorage keys and prefixes, never `wds:` keys) and calls `map` once per old row: `old = { source ("localStorage" or "db/store"), key, value, id }`, `old.id` is a stable id built from a random per-browser tag (localStorage `wds:migrate:<id>:tag`) and the key, `ref(key, source?)` returns the id of another row (pure: no existence check). `map` returns zero or more writes `{ collection, id, value, meta?, mime? }` or `{ name, value, mime? }`; a row for which it returns nothing is left alone and never deleted. The safety core:
  Two steps on two starts (round I): the first start only copies, the second asks whether to delete.
  1. Only the owner is asked, once per start; "declined" is not remembered. A member gets `{ status: "declined", why: "not-owner" }` and one console line.
  2. The question dialog (`migrate`: `migrate-backup`, `migrate-yes`, `migrate-no`) has a "Download a copy of the old data first" link: the backup ZIP `<id>-old-data-<yyyy-mm-dd>.zip` (`data.json` with every old row, files under `files/`; not encrypted; built from a fresh read with the same ZIP writer as the export).
  3. Writes are create-only, also for a record that the page has read (`base: null` on the first attempt). An existing record with other content goes through the normal conflict path (`onConflict` or the dialog); "keep theirs" counts as handled, an unanswered conflict counts as failure. Nothing is read back and compared any more (round I did; the likely loss is a `map` that forgets a field, which no read-back finds).
  4. After the copy the library remembers per vault, in localStorage (`wds:<scope>:<access ID>:migrated-<id>`), a list of hashes (SHA-256, 16 hex characters) of key and content of every claimed row, and says so in the outcome line. The result is `{ status: "migrated" }`; nothing is deleted.
  5. At the next start the owner sees the question `migrate-delete` (`migrate-delete-yes`, `migrate-no`, the same copy link): "Is everything in the app? Then delete the old entries from this browser." Only rows whose hash is in the list are deleted (a row changed since is not): IndexedDB per database in one transaction that compares each row again and aborts when one differs, localStorage keys only while they still hold the copied text. Rows for which `map` returns nothing are never touched; a row that `map` used only in part is deleted whole (the docs say so). Afterwards the list is cleared; a row that is left or changed is asked about afresh with the first question at a later start.
  6. Never in a sandbox: the second step is skipped there and the old data stays (the first step is the same everywhere). No test hook; the library's own tests delete in a non-sandbox scope.
  A failure (`{ status: "failed", why }`) goes to the console and, for the owner, to a failure dialog `migrate-failed` with the backup link; what was copied stays.
  Result: `{ status: "nothing" | "declined" | "migrated" | "failed", why? }` (the second start returns `nothing`). Wrong options reject with `UsageError` before anything is read; a second call in the same page returns the same promise. The app converts what it needs (a `data:` URL to a Blob) inside `map`; there is no `h.skip`, no `from`, no marker record, no copy names, no `migrate-large` view, no test global and no `deleted` in the result. docs/site/porting.md is the guide.
- **Stable attributes.** Every button, input, select, textarea and summary inside `.wds-root` carries `data-wds="<name>"`, every
  dialog `data-wds-view="<view>"` (set when the view is rendered, updated on every switch; `aria-busy` while it waits: view and no `aria-busy` = ready), notices `data-wds-notice="<key>"`. The names are listed in the header
  of `wds-ui.js`; a unit test walks every view and fails on a control without a name. Tests and wds-verify click these, so they work
  in any locale; `tools/README.md` has the paragraph for an app's own Playwright tests, and `tools/lib/dialog-internals.mjs` (one internal module: `createVault`, `unlock`, `confirmSheet`, `answerMigration` and the single steps) drives them for
  wds-verify and the repository tests. A scope with a join code needs the option `joinCode` of `createVault`; there is no real-scope test path (no `~/.wds/join-code`, no `deleteVault`, no test-vault paragraph in the prompt: wds-verify and the sandbox cover the paths, round I).
- **Sandbox** (§17): when the scope document has a `sandbox` field, every dialog title is prefixed ("Sandbox: " / "Testumgebung: "),
  every dialog shows a banner and a fixed corner badge (bottom left, `pointer-events: none`, above app and library dialogs) says that the data is deleted tonight. There is no page shift and no bar. The access sheet has no emergency code, the invite expiry is "until tonight". A wiped sandbox reloads the page and the unlock dialog says that the sandbox was emptied.
- **Server data shown by the dialogs** (scope name, privacy URL) is rendered as text; the privacy link is only used for `http(s)` URLs.

### 8.6 Build and tests

`client/build.mjs` concatenates the vendored hash-wasm Argon2id build, `wds-core.js` and `wds-ui.js` (in that order, classic script, no
bundler) into `client/dist/wds-<version>.js` (version from `client/package.json`; the bundle is one function scope, see §8.4), writes `wds-<version>.js.sri` (`sha384-<base64>`) and
`dist/hashes.json` (per version: file, SRI, SHA-256, size, escrow pins, retired escrow sets, frozen). The escrow key IDs (current and spare, §5.9) come from
`client/escrow-pins.json`, `WDS_ESCROW_PINS` or `--escrow-pins=` and are written into the bundle, retired sets from the `retired` list of that file,
`WDS_RETIRED_ESCROW` or `--retired-escrow=ID:UNTIL,…`; without pins vault creation fails unless the app passes
`escrowPins` (tests only; a bundle with pins ignores the option). The browser tests build their own pinless bundle into `client/test-results/bundle`, so `dist/` always holds the production build. `--freeze` marks a released version: later builds with different bytes fail. `scripts/test-client.sh` runs the node tests
(protocol, vectors, UI helpers, build, request timeouts and lost answers: `request-timeout.test.mjs`) and the Playwright UI tests (`client/test/ui.spec.mjs`, Chromium only, `file://` page,
in-memory fake server over HTTP): create,
passphrase rules, unlock, records, conflict, autosave, vault dialog (invite/redeem/revoke, export, lock), offline, history, recovery notices,
German texts, accessibility, SRI, lock = reload, the top layer (`ui-layers.spec.mjs`: library dialogs above app modals, also a reused app `<dialog>`, notices that take no click, the sandbox badge) and `store.migrateLocal` (`migrate.spec.mjs`, 29 cases served over `http://127.0.0.1` in Chromium, Firefox and WebKit; WebKit runs
in a persistent profile because an ephemeral context aborts Blob writes to IndexedDB; `migrate-unit.test.mjs` for the pure parts) and the dialogs under slow, failing and stalled requests (`dialog-stress.spec.mjs`, round G: 16 seeded rounds, a watcher for a dialog without a view, a long `loading`, more than one dialog and gaps of the page timer; a reload followed by the `unlock()` of `dialog-internals.mjs`; a view whose build throws).

**Integration tests** (`scripts/test-integration.sh`, `client/test/integration.spec.mjs`, config `client/playwright.integration.config.mjs`).
They start the REAL server (project venv, temporary database, scope made with the dev CLI, escrow keys generated for the run) and
load a REAL bundle built from the current sources with exactly those escrow keys pinned (so the production path for pinned
keys is the one tested), from a `file://` page (the bundle comes either from disk or from the server's `/datastore/client/` with
SRI). One Playwright project per engine; a browser that is not installed is skipped with a notice, `WDS_BROWSERS` forces a list
(`WDS_WEBKIT_EXECUTABLE` or any installed `webkit-*` build is used when the expected WebKit build is missing). They cover: vault
creation (join code), JSON and 5 MB binary records, list (also across list pages), history and restore, conflicts (412 paths and
the dialog in two contexts), invite with read role and the server refusing its writes, an unredeemed invite token being useless,
automatic key renewal at redemption, revocation with interrupted and resumed re-encryption (checked through the API: no old-epoch
blob remains, every version still passes its history commitment), passphrase change, non-envelope bodies, join code,
enrollment/suspension, quotas and limits, read-only mode (a second server process on the same database with a threshold that is
always exceeded), vault deletion, rate limits, the complete faculty recovery (escrow keys decrypt the keyring entry, escrow-signed
roster, recovered owner redeems, founder acknowledges, recovered owner revokes the founder; the 72 hour wait is skipped by
editing the recovery row of the temporary database; the operator side is done by the test environment with the core internals,
`client/test/integration-env.mjs`), and a canary check: no request body, URL or database file contains any canary
text, passphrase or attachment marker (with positive controls for the detector). The same config runs
`client/test/docs.spec.mjs`: the example app of `integration.md` taken from the rendered page and run from `file://` with the
documented script tag and CSP (plus a negative control without `'wasm-unsafe-eval'`), the `onerror` fallback, and the export
page both as served and as a saved copy opened from `file://`.

### 8.7 Collections (index record, op replay)

A list of records needs an index, and two devices must not lose each other's items. `store.collection(prefix, { meta })` keeps, next to the item records `prefix + id`, one index record
`<prefix>.index` (outside the prefix, so `list(prefix)` does not return it) with `{ wds: "collection/1", items: { id: { c, v, m } } }`: `c` creation time (sorting only), `v` the version of the item record
the entry describes, `m` a small meta object (at most 512 bytes) so that lists render without loading items.

**Merge by operation replay.** The collection holds `base` (the last index read from or written to the server, with its version) and a queue of pending operations (`upsert`, `remove`). What the app sees is
`apply(pending, base)`. An index write stores that value with `If-Match: base.version` (`If-None-Match: *` when the index did not exist; the write never falls back to what the client happens to know). On a version conflict the
library takes the server's index as the new base, applies the pending operations again and retries (10 rounds, 50 to 500 ms of jitter). Operations leave the queue only when a write containing them succeeded. Writes are
coalesced; each call resolves when a write with its operation succeeded, and every waiting call rejects with the error (and `err.stored = true`) when a write fails, the operations staying queued for a retry.
An `upsert` that carries a record version lower than the entry's `v` is ignored (a delayed update of an older save never replaces the newer title of another device). No client clock decides anything and there are no
tombstones: an id removed on one device stays removed, additions of other devices stay. Reads and writes of the index take turns, so a slow read cannot overwrite a newer base.

**`set` is an upsert.** `set(id, value, { meta, mime, created })` writes `prefix + id` and queues an `upsert`: an id the index does not have gets an entry (`created`, by default now, decides only its place in the list), an id it has keeps its `c` and gets the new meta. `add` with an id that exists is a conflict like any write to a record the page has not read; `set` on a record that exists but that the page has not read (it is only in the index) is the same conflict (§8.2), never a silent overwrite. `created` exists on both so that an import or a migration keeps the old order (round E; before, `set` ignored it).

**Write order and repair.** `add` and `set` write the entity first and then queue the index operation; `remove` deletes the entity first. A failure between the two leaves a record without index entry (an
"orphan"): it is queued whenever the page lists the vault anyway, the export repairs it on the way (it downloads every item anyway), and the library flushes everything queued before a lock or unload.
Meta changes from autosave are written at most every 10 s. Cost: every index write re-encrypts and uploads the whole index (keep meta small, a few thousand items per collection at most).

The alternative that was rejected: last-writer-wins with timestamps and tombstones (needs trustworthy clocks and tombstone pruning; one device with a wrong clock would delete items of the others).

## 9. "No plaintext reaches the server": verification

1. **By construction:** only the library talks to the server, and it has no unencrypted path.
2. **SRI:** the browser refuses a library file that differs from the published hash.
3. **CSP** recommended in every app (exact text in the developer doc):
   `default-src 'none'; script-src 'unsafe-inline' 'wasm-unsafe-eval' https://wiai.uni-bamberg.de/datastore/client/;
   style-src 'unsafe-inline'; img-src data: blob:; connect-src https://wiai.uni-bamberg.de/datastore/api/;
   base-uri 'none'; form-action 'none'` (`'wasm-unsafe-eval'` is needed for Argon2id). `'self'` is
   left out because its meaning on `file://` differs between browsers. The text is built by `docs.csp_policy`; `wds-verify` carries the
   same string (a test compares them) and accepts only the inert additions `font-src data:`, `media-src blob: data:` and `img-src https://host`.
4. **Server envelope checks** (§7.4).
5. **Integration test with canaries** (`client/test/integration.spec.mjs`): every request body a browser sends to the real server over a whole run is searched for canary plaintexts (raw, hex, base64 at every alignment, and base64url blobs inside JSON), and so are the server's database files and log.
6. **`wds-verify`** (`tools/wds-verify.mjs`) – a smoke test, not a proof. Node + Playwright, run by the developer's Claude
   from a clone of the public repository (https://github.com/UBA-PSI/wiai-datastore) against a local copy of the real server (the
   "mock", needs Python 3.13) or the public sandbox of the real service (no Python, no build; §17):
   - static: script tag present with a known version and the matching integrity hash; CSP present and no broader than
     the template; no external scripts; no `fetch`/`XMLHttpRequest`/`WebSocket`/`sendBeacon`/form actions to the
     datastore host outside the library;
   - dynamic: open the app via `file://` (library URL mapped to the mock), create a vault, put unique canary strings
     into every input, textarea and contenteditable, trigger save actions (heuristics plus optional steps in
     `wds-verify.json`), then fail if a canary appears raw, URL-encoded, base64, hex or UTF-16 in any request URL,
     header or body, **or** in localStorage, sessionStorage, IndexedDB, cookies, console output or downloads (except
     those created by the export in the vault dialog);
   - also flags: `set` called three or more times within a second per name without a button press in between (suggest `autosave`), one
     record holding the data of several items or the whole app state (suggest splitting); steps can also select files (`upload`);
   - the library's dialogs are driven by their `data-wds` / `data-wds-view` attributes (§8.5), so any locale works (`--locale`,
     `locale` in `wds-verify.json`); the app's own buttons are found by text or by `data-wds-verify="save"`;
   - after the save round the tool reloads the page, unlocks again and checks that the typed values are visible. It looks right after the
     unlock and after **every** `afterReload` step (tabs, lists) and takes the union. Expected back are only values the app showed as text
     before the reload or wrote to the store (`set`, `autosave`, the collections' `add`, `set`, `autosave`), so rejected input is left out
     and an autosaved editor that is never read back is a warning; an `afterReload` fill that repeats a typed value fails (the tool reads
     field values and would find its own text);
   - **migration test** (`seed` in `wds-verify.json`: the old local-only page and steps that fill it): the tool runs the old page in the same
     browser context, snapshots the whole old storage, then runs the new app. Findings: "Seed: the old app" (the old storage holds the values),
     "Migration: old data visible" (only screens after reload and unlock count; nothing written fails), "Migration: old data only encrypted"
     (seed values only in a JSON backup download or in an old place that did not grow), "Migration: old data deleted / kept in the sandbox"
     (mock: everything gone, leftovers fail when the migration visibly ran, `seed.keep` names what may stay; sandbox: kept). The tool answers the library's migration dialogs itself (`migrate-backup`, `migrate-yes`; on the mock, which is no sandbox, also the second start's `migrate-delete-yes`). The sandbox run cannot prove that
     visible values came from the vault (the old data stays there); the mock run is that proof;
   - "Library version released" (version not frozen) is information, not a warning; "Privacy sentence" (info) says when neither the page nor
     the README next to it has the official sentence; "onerror fallback" passes for the documented handler, is info for a translated message
     and warns for a missing or different handler;
   - scope check: the app's own scope document is fetched; the report prints the limits and a non-active status (the policy has no second host);
   - robust dialog handling (round F, after the flaky "dialog handling failed" warning of the second clean-room trial): a library dialog with `aria-busy` or in `loading`/`progress` is "not ready" (wait), not unexpected, one in the view `error` gets `retry` (three times at most) and every timeout names the state of the dialog (`describeDialog`, `dialogSummary`). Round G: `describeDialog` tells "no dialog" (`null`) from "the page did not answer" (`{ unresponsive: true }`, e.g. while Argon2id blocks the main thread), `viewOf` turns the latter into `''` (not ready), `formError` is one bounded `evaluate`, and `unlock`, `waitForSheet` and `answerMigration` accept "closed" only from a look that was answered; fields are filled through `fillWhenReady` (waits
     for an editable field, retries, checks the value), an error caused by the page changing under the call is retried, and a note keeps
     several lines of Playwright's call log (`briefError`). A click that something covers is named in the error (notices take no click). "Typed values neither shown nor written" names
     the fields (at most five). The static check "hand-storage" finds app code that reads IndexedDB or removes localStorage keys itself next to a `store.migrateLocal` call (the library does that safely); a call of `migrateLocal` itself is an info.
     When the library asks the take-over question the tool downloads the backup and presses "Take over" itself;
   - output: Markdown report for the app's README, ending with a "Not tested" section (second device and conflicts, a read-only member, the buttons the tool does not press, hidden fields, and that Firefox and Safari find old data only under the same file name in the same folder).

   Implementation (`tools/wds-verify.mjs`, `tools/lib/`): the "mock" is the real server (`.venv` or `WDS_PYTHON`; without Python 3.13
   and its packages the tool stops with a message, `--static-only` skips the dynamic part). The mock gets fresh escrow keys, so
   it serves a library built from `client/src` with exactly those keys pinned, and the page under test is a copy whose
   integrity attribute is that bundle's hash (the production hash cannot match a mock that does not hold the faculty's keys).
   Chromium maps `https://wiai.uni-bamberg.de/datastore/` to the mock, blocks every other host and records every request; the
   scope the app names is created in the mock on first use. In-page hooks log `fetch`, `XMLHttpRequest`, `WebSocket`,
   `sendBeacon` and form calls with their caller (library or app) and the `set`/`autosave` calls of the store.
   Canaries are searched in every encoding listed above plus base64url, hex of UTF-16LE and base64 at three alignments, also in the
   mock's database files. The run fails when it cannot make the app store anything (no vault, no record write): a pass must
   mean that data was written and searched. Library hashes come from `client/dist/hashes.json` (`--hashes` overrides).
   The published hashes are read from `https://wiai.uni-bamberg.de/datastore/client/hashes.json` first and from the clone's
   `client/dist/hashes.json` otherwise. `wds-verify.json` is an object `{ locale?, steps?, afterReload?, seed? }` (`seed: { page, steps, keep? }`) with the steps `click`,
   `fill` (a `{canary}` in the text becomes a generated token), `select`, `press`, `upload`, `download` (a download the person asks for is reported, not counted as a leak) and `wait`.
   One documented use: `node tools/wds-verify.mjs app.html [--config wds-verify.json]` against the sandbox (the tool makes a copy of the page whose scope is the sandbox). `--target mock|auto` (the default is `sandbox`), `--hashes`, `--locale`, `--wait-ms`, `--strict`, `--scope-check off`, `--heading-level` and `--json` are internal (repository tests, CI; tools/README.md, "internal"); on the mock the production scope check is skipped. Target `auto`: mock when Python is there, else the sandbox if reachable, else static checks only;
   `--sandbox-copy <out.html>` writes a copy whose `WDS.connect` scope is the sandbox, for trying the app by hand. Static checks also fail
   the sandbox ID in an app file, CSS that hides library elements and `localStorage.setItem` with a value built by `JSON.stringify` or a template
   or with a key under a prefix that `migrateLocal` names (data, not a preference; a plain string is no finding), and warn about deleting old local data without a sandbox guard.
   Further options (internal): `--strict` (warnings fail), `--out`, `--json`, `--heading-level <1-5>` (the report title gets that many `#`, its sections one more: 3 under a README's `## Verification`), `--script-tag` (prints the complete tag with its `onerror` handler and the CSP meta tag; with `--hashes client/dist/hashes.json` the tag of an unreleased build). A clone whose library is newer than the service is reported as "clone is newer than the service", not as outdated.
   `tools/lib/dialog-internals.mjs` is the one internal module that drives the library's dialogs (`createVault`, `redeemInvite`, `unlock`, `confirmSheet`, `answerMigration` and the single steps) for wds-verify and the repository tests; it is not an interface for apps (an app's own Playwright tests select the dialogs by their `data-wds` attributes, tools/README.md). After a `lock()` the page reloads: wds-verify checks the reload and that no typed value is in the page before the unlock.
   Exit codes: 0 passed, 1 a check failed, 2 the tool could not run, 3 the sandbox is unavailable (not an app finding). Tests: `scripts/test-tools.sh` with a correct and a
   deliberately leaky example app (`tools/test-apps/good`, `bad`).

## 10. Dashboard

Dashboard at `/datastore/dashboard` (`/datastore/dashboard/` redirects there; `/datastore/` is the public landing page, §13), login via login.psi (app `wiai-datastore`, callback
`https://wiai.uni-bamberg.de/datastore/_lpmiddleware/login`). Server-rendered HTML, German by default with an English
switch, light and dark scheme, no external assets, no inline event handlers (one style and one script element with a
per-response CSP nonce). Built in `server/wds_server/dashboard.py` (routes and pages), `loginpsi.py` (login.psi protocol),
`access.py` (sessions, staff rule, roles), `scopes.py` (scope logic shared with the operator API), `ui.py` and `texts.py`
(layout, bilingual texts), `prompt.py` (the prompt for Claude and the CLAUDE.md / AGENTS.md section), `privacy.py`.

- **Staff (scope admins):** "My apps" (name, app ID, status, vaults, size) and the form to create an app. The dashboard has a **default view for lay staff** and an **expert view** (round F; the home page explains what an app and a vault are, the terms are explained where they first appear, and a link into the folded expert area opens it): the create form asks for the name, the contact e-mail (prefilled with the person's own) and an optional description, and says which standard variant it applies (vaults only with the join code, the default limits, a short name always made from the name). The page of an app shows "Next steps" (copy the text for Claude; hand the join code to the users; what the users need to know), the usage (vaults, storage), a help box and the app ID, then a folded `<details>` with the expert settings; the operator sees the expert area open (round J: no `wds_expert` cookie). The glossary is not a separate page: every term of the lay view is explained in plain words where it first appears (`texts.py`): app (a small program in the browser that stores its data encrypted on the faculty's server), vault (one person's encrypted storage), app ID (not secret, Claude writes it into the app), join code (handed on by the admin, never part of the app), passphrase, emergency code and access sheet, breach check (the faculty server asks Pwned Passwords in the USA on the person's behalf with part of a checksum; the service sees neither the passphrase nor the IP address), checksum, the operator ("der Betrieb", the team that runs the datastore), versions (instead of "Fassungen"). The lay view gives no terminal instructions; next to the join code one sentence says that Claude does not need it (Claude tests in the sandbox) and that it never goes into the conversation; the help box says which documents are written for Claude (English) and links the guide for users. Sizes are in MB (§10.1). Per scope (expert area): facts, the
  script tag, the CLAUDE.md / AGENTS.md section (each copyable; the prompt is in the next steps), settings (name, description, contact), join code (rotate), the limits (a form: each value up to its ceiling, empty = default, sizes in whole MB; also open to the operator, who acts for the admins and is audited as the operator; read-only while the operator has paused the app), co-admins (up
  to 20, Uni ID or e-mail address; the creator cannot be removed), vaults (ID, created, last write, size, state; delete vault, no contents), (the operator only: pause and resume), the last audit entries and the full
  audit page, and "delete scope" after typing the scope ID.
- **Operator:** server state (disk use, read-only mode, the disk budget of §10.1), all scopes with creator, size and
  scope limit (the sandbox with a badge; its scope page is read-only and shows the wipe schedule, because the `[sandbox]` section of
  the configuration owns it); global defaults and ceilings read-only (they come from the configuration management); blocked Uni IDs (block, unblock; blocking
  ends the person's sessions); escrow status (number of vaults whose head names the current, the spare or another set);
  recovery requests and the recovery audit; the full audit log (`/operator/audit`). The operator can open and act on
  every scope.

**Text for Claude** (round J: one nearly constant English text, produced by `prompt.claude_text`, that is also the CLAUDE.md / AGENTS.md section; the dashboard explains its purpose in German) holds the scope ID, the instruction to read `<base>/llms.txt` first and follow its rules, the official privacy sentence (`PRIVACY_EN`: "Data is end-to-end encrypted; the faculty holds a recovery key for emergencies."; the breach-check sentence belongs to the privacy pages and users.*.md, not to this text), the join-code rule (a secret of the staff, never in the app, the files or the chat), running wds-verify against the sandbox, and the line to keep the section in CLAUDE.md and AGENTS.md. The limits and the rules are read through the `llms.txt` link; the script tag is in `integration.md` and the dashboard's expert area, not in the text. Each sentence is one line, so the copy box wraps cleanly.

Built as follows:

- Routes under `/datastore/`: `/dashboard` (login page or my scopes; after login the default target), `/login` (start), `/_lpmiddleware/login` (callback),
  `/logout` (POST), `/scopes` (POST, create), `/scopes/{id}` and `/scopes/{id}/audit`, the form posts below a scope
  (`settings`, `join-code`, `admins`, `admins/remove`, `vaults/{v}/delete`, `suspend` and `resume` (operator only),
  `resume`, `delete`), `/operator`, `/operator/audit`, `/operator/block`, `/operator/unblock`, `/privacy`. Forms
  are `application/x-www-form-urlencoded` (at most 64 KiB, parsed with the standard library) with a per-session CSRF
  token; requests marked cross-site (`Sec-Fetch-Site`) or with a foreign `Origin` are refused. Dashboard pages send
  `Referrer-Policy: same-origin` (with `no-referrer` browsers put `Origin: null` on our own forms).
- Login: the nonce cookie (`__Host-wds_login`, `SameSite=Lax` because it must survive the cross-site return) holds
  `<time>.<random>`, is valid for ten minutes and for one response. The callback answers with a small page that navigates
  on by meta refresh instead of a 303, because a redirect continuing the cross-site navigation would not carry the
  `SameSite=Strict` session cookie. Without a configured login.psi key file the dashboard says that login is not
  configured; the data API is not affected. `[dashboard] dev_login` replaces login.psi by a form for tests and local
  development only (the server logs a warning).
- Who gets in: operators; staff by the rule of §6; anyone listed as co-admin of a scope (by Uni ID or e-mail). Blocked IDs
  never get a session. Only staff and operators can create scopes, staff at most 5 active ones each. The matriculation
  number is checked and never stored. Denied logins are audited with the user ID.
- Sessions: `sessions` table, the cookie `__Host-wds_session` holds 32 random bytes (only the SHA-256 is stored), idle
  timeout 2 h and absolute timeout 12 h (`[dashboard] session_idle/session_absolute`). Authorisation is computed per
  request from the tables and the configuration, never cached in the session.
- Only the operator suspends and resumes a scope (`suspended_by` is gone). Suspended apps can still read and export but not
  write (`403 scope_suspended`). Deleting a scope soft-deletes its vaults (purged after 30 days), wipes description, contact
  and join code, and the scope row goes with the last vault. The byte limits of all scopes together are checked against
  70 % of the data disk when a scope is created or a limit raised; limits below the largest stored value are refused.
- Audit entries of the dashboard are `user:<id>` or `operator:<id>`; all audit entries are deleted after one year by the
  maintenance sweep.
- `/datastore/privacy` is the Art. 13 GDPR page for both groups, app users and dashboard users (German by default,
  English with `?lang=en` or an English `Accept-Language`). Controller: the university; operation: the PSI chair. Its date
  and the sentence on VM backups come from `[privacy]` in the configuration; both are still placeholders ("wird
  festgelegt", §16). The create dialog of the library links to it through `privacy_url` of `GET /scopes/{scope}`
  (default `<public_base>/privacy`).

### 10.1 Quotas

| Limit | Operator default | Ceiling per scope | Set by scope admin |
|---|---|---|---|
| Max value size (plaintext) | 10 MB | 25 MB | ≤ ceiling |
| Bytes per vault (incl. history and day states) | 200 MB | 1 GB | ≤ ceiling |
| Vaults per scope | 50 | 500 | ≤ ceiling |
| History versions | 10 | 50 | ≤ ceiling |
| Bytes per scope | 2 GB | 10 GB | ≤ ceiling |

- Day states (§1) count against the vault and scope quota; the worst case per record is `history_versions` + 30 stored versions. Under quota pressure the server drops day-only versions first, oldest first (PROTOCOL 5.3), so a write is refused only when that is not enough; a roster change that is not protective drops them the same way. The scope quota is shared by all vaults of the scope, so in a full scope the day states of one vault can go for the writes of another (oldest first, whoever owns them). The window of 30 days is fixed (`history_days`, published in the scope document and in `usage`), not a limit a scope admin can set.
- Sizes: 1 MB = 1,048,576 bytes (2^20), 1 GB = 2^30 bytes, in the documents, the dashboard, the prompt and wds-verify; the configuration and the API carry exact bytes (`max_value_bytes` 10485760). The Argon2id memory (64 MiB) is a cryptographic parameter and keeps its binary name.
- Defaults and ceilings come from `[limits.defaults]` and `[limits.ceilings]` in the configuration. A scope's admins
  change its values within the ceilings on the dashboard; the operator does the same for any scope in the operator view, with `cli limits` or the
  operator API (`PATCH /admin/scopes`). Raising beyond a ceiling means changing the configuration. Every change is audited (`limits_updated`, with the actor).
- Data and local backups live on separate virtual disks (50 GB data disk, 50 GB backup disk, §12). The sum of all scopes'
  byte limits must stay below 70 % of the data disk (35 GB, i.e. 17 scopes at the default 2 GB); the dashboard refuses
  limits beyond that (operator can grow the disk). Disk use is measured with `statvfs` on the database directory.
- At 85 % disk use (`read_only_threshold`) the server enters read-only mode (`503 read_only`, `Retry-After: 3600`).
  Still allowed: reads, deletes, history purges, exports, dashboard logins and pages (creating a scope is refused), and the
  operations that do not grow data – protective roster versions (revocation, renewal adoption, escrow switch, epoch
  drop), rekey, redeem, passphrase change, recovery (PROTOCOL 8.6).

## 11. Server

- Debian 13 packages only: `python3-starlette` (0.46.1), `python3-uvicorn` (0.32.0), `python3-nacl` (1.5.0, used for
  the login.psi SecretBox); no `python-multipart` (dashboard forms are `application/x-www-form-urlencoded`, parsed with
  the standard library), no other third-party package. Security fixes arrive through unattended-upgrades. No venv, no pip
  on the server; local development uses `.venv` with exactly these versions.
- Started as `/usr/bin/python3 -m wds_server --db <path> --config /etc/wiai-datastore/config.ini --host … --port 8000
  --forwarded-allow-ips <proxy address>`; uvicorn with access log off, no `Server` header, no WebSockets. One process; the
  Starlette app (`app.py`) has one module per endpoint group (`api_public`, `api_vaults`, `api_slots`, `api_records`,
  `api_admin`, `api_static`, `docs`, `dashboard`). Database work runs in a thread pool.
- Configuration (INI): `[sandbox]` (the public sandbox, §17), `[server]` (public base, client and docs directories, disk path, read-only threshold, sweep
  interval, privacy URL, library latest/deprecated, `pwned_url` for the breach check, empty = off), `[loginpsi]` (key file, app, URL), `[dashboard]` (operators,
  session timeouts, `dev_login`), `[privacy]` (date, backup sentences), `[limits.defaults]`, `[limits.ceilings]`,
  `[ratelimit]` (including `pwned`/`pwned_window` for the breach check), `[escrow]` (current and spare public keys, both required), `[operator]` (token hashes).
- SQLite in WAL mode, blobs inside SQLite, `synchronous=FULL`, `auto_vacuum=incremental`, `secure_delete=ON`,
  `foreign_keys=ON`; a pool of 16 connections. Schema migrations keyed on `PRAGMA user_version`; an older server refuses
  a newer schema.
- Tables: migration 1 `scopes`, `vaults`, `rosters`, `slot_ids` (every slot ID ever used per vault), `slots`,
  `keyring`, `records`, `record_versions` (history and tombstones), `recoveries`, `audit`; migration 2 `access_ids`
  (every access ID ever used; never purged) and `vaults.roster_bytes`; migration 3 the dashboard columns of `scopes`
  (description, contact e-mail, creator, suspended by), `scope_admins`, `sessions`, `blocked_users`; migration 4 the `meta` table (key/value, e.g. the last sandbox wipe); migration 5 (round J) drops `scopes.enrollment`, `scopes.hibp`, `scopes.suspended_by`, `vaults.recovery_contact` and `recoveries.method` and cancels pending code-less recoveries; migration 6 (round L) the index `record_versions(vault_id, created)`; migration 7 (round L) `records.created` (time of the first write, backfilled from version 1 where it is still stored). Vault byte usage is
  cached in `vaults.bytes` and adjusted in the same transaction as every write. Rate limits are in memory.
- Maintenance runs inside the service every `sweep_interval` (default 3600 s; also `python -m wds_server.cli
  maintenance`): purge vaults without records 7 days after creation and deleted vaults after 30 days, history pruning,
  removal of deleted scope rows without vaults, audit entries older than one year, expired sessions, incremental vacuum,
  WAL checkpoint. There is no separate timer.
- Serves, besides the API: `/datastore/` (German landing page, no login), `/datastore/en` (English; `/datastore/en/` redirects with `308`, and `?lang=` on either page leads to the other language with `302`, for old links to the dashboard home) and `/datastore/landing.css` (their stylesheet; the pages carry a CSP with `style-src 'self'`, no script), `/datastore/dashboard` (dashboard, §10), `/datastore/privacy`, `/datastore/llms.txt`,
  `/datastore/docs/` (index), `/datastore/docs/<name>` (rendered HTML) and `/datastore/docs/<name>.md` (raw Markdown),
  `/datastore/client/…` (including `/datastore/client/hashes.json`, `no-cache`), `/datastore/export/` and `/datastore/export/wds-export.html`, `/datastore/healthz`; `/datastore`,
  `/datastore/docs` and `/datastore/export` redirect with `308`. The documentation and the landing page are read from `docs/site` on every request;
  placeholders such as `{{script_tag}}`, `{{csp}}` and `{{escrow_ids}}` are filled from `client/dist/hashes.json` and the
  configuration, so a deploy is enough to update them. A small built-in Markdown renderer escapes all raw HTML.
- Response headers set by the app itself: HSTS, `X-Content-Type-Options`, `Referrer-Policy: no-referrer` (dashboard:
  `same-origin`); a nonce CSP on dashboard pages and `default-src 'none'` on documentation pages.
- No access log. Audit log for dashboard actions, operator calls, vault creation, roster changes (including
  revocations) and recoveries (no IPs).
- Command line: `python -m wds_server.cli create-scope` (development), `maintenance`, `sandbox status|wipe`, `operator-token` (generates a token
  and its hash).
- Tests: unittest for the server (`scripts/test-server.sh`, `server/tests`, including the dashboard, login.psi, privacy
  page and documentation routes); node and Playwright tests for the library and the dialogs against an in-memory fake of
  the API (`scripts/test-client.sh`); Playwright integration tests of the real server and the real bundle in Chromium,
  Firefox and WebKit (`scripts/test-integration.sh`, §8.6); tests of `wds-recover` and `wds-verify`
  (`scripts/test-tools.sh`).
- Client build: the vendored hash-wasm 4.13.0 Argon2id build (MIT; checksum in `client/vendor/SHA256SUMS`, npm tarball
  integrity in `client/vendor/README.md`); the library does not depend on a native Argon2 in WebCrypto, which browsers do
  not offer uniformly.

## 12. Infrastructure

The service runs on one virtual machine of the university (Debian 13) behind the university's reverse proxy, which serves
https://wiai.uni-bamberg.de/datastore/ (prefix not stripped, redirect from `/datastore`, body limit 32 MB) and writes no request
log for that path. The details of the installation (host names, addresses, firewall, backup jobs) are internal and not part of this repository.
What the design relies on:

1. **Packages and process.** Debian packages only (starlette 0.46.1, uvicorn 0.32.0, nacl 1.5.0), one hardened systemd unit
   running `python3 -m wds_server` as an unprivileged service user, with `--forwarded-allow-ips` set to the proxy's address
   (client IPs for the rate limiter come from `X-Forwarded-For` of that peer only).
2. **Disks.** A data disk for the SQLite database (XFS) and a separate backup disk; a nightly `sqlite3 .backup` with an integrity
   check keeps 2 copies. The in-service sweeps (§11) replace a separate maintenance timer. The virtual machine itself is covered by
   the university's backup jobs; the privacy page takes its backup sentence from the configuration (§16).
3. **Configuration.** `/etc/wiai-datastore/config.ini` is written by the configuration management of the operator. It holds the
   public keys of the escrow sets, the SHA-256 of the operator token and the other settings (see `server/config.example.ini`).
4. **Deploy.** A script runs the server tests, uploads `server/wds_server`, `client/dist` and `docs/site` to the VM and
   calls an install script (backup, restart, health check). Nothing in this repository is deployed by itself.
5. **login.psi.** The dashboard logs in through the university's login.psi; the application is registered there and its key file
   is installed on the VM (`[loginpsi] key_file`). Without the key the dashboard says that login is not configured; the data API runs regardless.
6. **Monitoring.** `/datastore/healthz` is checked by the university's uptime monitoring; a disk alarm is planned.

## 13. Documentation

Sources in `docs/site`, served by the app (§11), always for the deployed library version (the script tag, hash and CSP are
filled in at request time). Their public source is the repository https://github.com/UBA-PSI/wiai-datastore.

- `/datastore/llms.txt` – index for LLMs: what this is, the escrow exception, the rules that matter, links to the pages
  below, facts to quote correctly, the public repository for wds-verify, and the sandbox scope ID with its limits and wipe time (only when
  the server has a `[sandbox]` section). At most 45 lines; since round I no index of the guides (each fits one Read).
- `/datastore/docs/integration.md` (also as HTML at `/datastore/docs/integration`; at most 350 lines, one Read) – for the developer's Claude: register a
  scope; the script tag with its `onerror` fallback; one fixed CSP; the API table (about 18 names) with autosave; where data lives; modelling (one record per entity, collections, files as a recipe, downloading a stored file); conflicts (the dialog and one `onConflict` example); members and the vault dialog; errors; wds-verify (one command, when to write `wds-verify.json`); what to tell users; a complete minimal example app of about 90 lines with a linear start (`await store.unlock(); render(await notes.load()); store.onChange(...)`). The rules live only in llms.txt (at most 8 one-line rules); the checklist and the forbidden patterns of integration.md point to it.
  Downloads the person asks for and forms with `preventDefault` under `form-action 'none'` are allowed and say so. The code recipes run in three engines against the real server (`examples/docs-recipes.spec.mjs`).
- `/datastore/docs/porting.md` (HTML at `/datastore/docs/porting`; at most 150 lines) – porting an existing app: the inventory table, replacing the storage calls, an import of an old export file with ids derived from the old key (get before set), `store.migrateLocal` (the call, the map contract `map(old, ref)`, the four safety facts, what the person sees, one example: a localStorage JSON, IndexedDB notes with a `data:` URL converted in a 4-line helper, a reverse `ref`), and testing in the sandbox with the `seed` block of wds-verify.
- `/datastore/docs/users.de.md` and `users.en.md` – for app users: passphrase, access ID and emergency code, new
  device, sharing, conflicts, what the faculty can see (escrow), recovery, export, going back to an earlier day.
- `/datastore/docs/operator.md` – places, escrow key handling, recovery, quotas, read-only mode, deploy and releasing a
  library version, backups and restore, escrow key compromise.
- `/datastore/docs/` – index of these pages; `/datastore/export/` – the export and restore tool (§8.3).
- The privacy notice is not a Markdown page but the server-rendered `/datastore/privacy` (§10).
- Outside the service (round K): `README.md` for people (problem, solution, approach, getting started, what a migration
  asks of the developer); `CLAUDE.md` for work on this repository. The landing page (`docs/site/landing.de.html`, `landing.en.html`, `landing.css`,
  served by the service itself at `/datastore/` and `/datastore/en`, placeholders as in the other served files) is the front page for staff who build
  apps (first) and for the people who use them (section `#nutzen` / `#use`); its header carries "Anmelden / Zum Dashboard" and the language link, its
  last list links the source code on GitHub for developers. No GitHub Pages site. README and landing page carry the author byline (the one form check-public allows). The landing page carries an architecture figure (inline SVG compiled from a psi-slides `::: draw` block, a wide and a tall variant switched by a media query, styled from `landing.css` under `.arch`): the person enters the real data into the app on their own computer, the AI tool builds the app beforehand with test data, only encrypted data reaches the server. Landing page and dashboard share the header band of the faculty's other tools (university blue, carrier line in small capitals, quiet text links); the dashboard footer links back to the landing page.

## 14. User processes

- **Developer:** dashboard → create scope → copy the prompt for Claude (it contains the script tag and the CLAUDE.md /
  AGENTS.md section) → Claude integrates (or ports an existing app) using `llms.txt` and `integration.md` → Claude runs
  `wds-verify` (mock or sandbox) and puts the report into the README → share the HTML file and the join code.
- **Trying the service without a scope:** any developer's Claude can run an app against the public sandbox (`wds-verify --target
  sandbox` or `--sandbox-copy`); data there is deleted every night.
- **New user:** open app → "Create my vault" (join code if required) → passphrase → download/print access sheet → work.
- **Other device / cleared browser:** type the access ID (remembered per scope on a known device) → passphrase.
- **Share:** owner → Share → role → invite code → recipient enters it, chooses a passphrase → owner sees
  "redeemed".
- **Revoke:** owner → Vault → revoke → progress bar while re-encrypting (resumes later if interrupted).
- **Forgotten passphrase:** recovery procedure (§5.9).
- **App retired:** scope admin deletes the scope after warning; vaults soft-deleted, purged after 30 days; users can
  export via the app (vault dialog, "Export everything") or `/datastore/export/` (before the deletion).

## 15. Work packages

| # | Package | State |
|---|---|---|
| 1 | Spike: crypto core (envelope, Argon2id, slots, roster signatures, keyring, ECIES) with test vectors; `file://` behaviour | Done: `PROTOCOL.md`, `client/test/vectors.json`; `file://` behaviour covered by the integration tests in Chromium, Firefox, WebKit (§4). Open: Argon2 timing on faculty hardware, real Safari and Edge. |
| 2 | Server API, SQLite, envelope checks, rate limits, quotas; unittest | Done (`server/wds_server`, `server/tests`). `wds-verify` uses a local copy of the real server instead of a mock mode. |
| 3 | Library: dialogs, conflicts, sharing, revocation and re-encryption, export; browser tests | Done (`client/src`, `client/test`). Version 1.0.0 released and frozen (round K). |
| 4 | `wds-verify` | Done (`tools/wds-verify.mjs`, `tools/lib`, `tools/test`). |
| 5 | Dashboard (login.psi, de/en), audit, privacy page | Built, tested and deployed; login.psi application registered; first real login pending. |
| 6 | Escrow tools `wds-keygen`, `wds-recover`; operator documentation | Done; production escrow keys generated and pinned. |
| 7 | Infrastructure (§12) | VM, proxy, deployment role and script done; monitoring open. |
| 8 | Documentation, example app, pilot with one real app | Documentation, export page and example app done and deployed; porting trial of an existing app done (round D); clean-room porting trials done (rounds E, F, G, H); public sandbox deployed; pilot with one real app open. |

## 16. Open points

- **Owner decisions of round I, applied in round J:** no key file (the unlock dialog already
  remembers the last access ID per scope); route the breach check through the datastore server; one nearly constant English
  prompt that is also the CLAUDE.md snippet; the join code as the only enrollment mode; no recovery contact (the recovery code with the 72 h wait
  as the only path); no manual key renewal; no "Download both" in the conflict dialog; "Notfallcode" instead of "Wiederherstellungscode";
  fewer dashboard knobs (limits read-only, no admin self-pause, no slug field, no `wds_expert` cookie, two vault-table columns fewer).
  Round J applied all of them (this document describes the state after it).
- **Next (round K done):** the fifth clean-room trial ran and its fixes are in; 1.0.0 is frozen. Open for the owner: deploy the
  frozen build (the landing page and the dashboard move with it: front page `/datastore/`, dashboard `/datastore/dashboard`), send the announcement.
- **The hang of the round G trial is not proven.** One of four runs of the trial's own test timed out in `unlock()` after a reload with an
  empty `data-wds-view`; it was not reproduced. The most plausible cause, in the drive code (now `tools/lib/dialog-internals.mjs`), is fixed (IMPLEMENTATION-LOG, round G).
- **Deferred from round D:** `wds-verify --role read` (testing an app as a read-only member) and a Claude skill/plugin for the service.
- **Library 1.0.0 is frozen** (round K): every later change to `client/src` needs a new version number in
  `client/package.json`; `node client/build.mjs` refuses different bytes for 1.0.0.
- **Monitoring:** a disk alarm and the uptime check (§12).
- **Data protection:** entry in the processing register; the privacy page's date (`[privacy] updated`) and the sentence on
  VM backups (`backup_retention_de/en`) are placeholders; a backup retention for the virtual machine versus the 30-day purge and the revocation promise of §2; wording of the escrow notice.
  Still open: who is controller for app data (faculty vs. scope admin). The privacy page names the
  university as controller for the storage service and tells app developers that they need their own notice for the
  content of their app.
- **Argon2id timing** on faculty hardware (target under 2 s, §5.2) has not been measured; real Safari, Edge and Electron
  are untested (§4).
- **Listing and export cost:** names exist only inside the encrypted records, so the library's internal listing (a collection without
  its index, the export) downloads every new or changed record once per session and an export reads every record twice. An encrypted index record would avoid it (spec change).
- **Member labels are unverified** (§8.5); signing them with the owner's `S` key would make them verifiable. Not in v1.
- Multiple human owners per vault: deferred beyond v1 (needs rules for owner removal).
- **Hostname is permanent in practice:** every distributed app hard-codes the library and API URL, and library URLs are
  immutable. `wiai.uni-bamberg.de/datastore/` must therefore stay valid (or be redirected, including CORS and SRI
  behaviour) for as long as apps exist. The operator decided to keep this address; a later move would need such a
  redirect.

Resolved since the design: scope creation is open to staff of all faculties (confirmed by the operator); the address is
fixed (above); the `file://` questions of work package 1 (CSP without `'self'`, SRI from `file://`) are answered by the
integration tests and did not change §9.3.

## 17. The public sandbox

**Decision (operator).** The service offers one public scope, `sandbox-000000`, so that any developer's Claude can run an app end to end against the real service without Python and without filling a real scope
with test vaults. It is configured in the server configuration (`[sandbox]`), not on the dashboard: open without a join code, small quotas (default 512 KB per record, 2 MB per vault, 2 versions, 500
vaults), every vault deleted every night after the configured wipe time (03:30 Europe/Berlin; the maintenance sweep runs it, so up to an hour later).

- **Wipe.** At the first sweep after each scheduled instant T the server purges every sandbox vault with `created < T`, soft-deleted ones included, one transaction per vault, then records T in a `meta` table.
  `access_ids` rows stay (random, no personal data; an access ID is never reused). The scope document carries `sandbox: { enabled, wipe_at, timezone, next_wipe, last_wipe }`.
- **No day states.** `history_days` is 0 in the sandbox (`GET …/states` answers an empty list): every vault is gone the next night, and all retained versions count against its small quota.
- **No recovery, and no separate escrow key set.** A vault of the sandbox is created with the faculty's pinned escrow keys like every other vault, because the client library has one fixed set of pins and a second set would
  need a second build or a runtime exception in the library that every app would have to trust. The decision: technically the escrow key opens sandbox vaults, but the server refuses every recovery and escrow request for them
  (`409 sandbox_no_recovery`), the access sheet shows no emergency code, and the privacy page says that abuse is answered by switching off or wiping, never by opening a vault.
- **Labelling.** The library prefixes every dialog title ("Sandbox: ..."), shows a banner in every dialog (with inline `!important` styles, so that app CSS cannot hide it) and, after unlocking, a fixed corner badge that takes no click and shifts nothing; wds-verify
  fails an app that hides it. A remembered access ID older than the last wipe is forgotten with a notice. Invites are limited to 3 per vault and expire before the next wipe; the vault dialog offers only that choice.
- **Capacity and abuse.** When the sandbox is full, the oldest vaults that were created and last written at least 30 minutes ago are evicted. Creation is limited per IP bucket (IPv6 /56), for the sandbox as a whole
  (503 `sandbox_busy`), and by the normal creation limit; a vault its owner deletes gives its creation back. The operator can switch it off (`enabled = false`) or wipe it (`sandbox wipe`).
- **Never in an app.** The sandbox ID must not appear in an app file (the data would vanish nightly): wds-verify fails such a file; `--target sandbox` and `--sandbox-copy` replace the app's own scope ID (the one
  `WDS.connect` uses) in a copy.

## Review log

Adversarial review (Fable), first round. Findings and what changed:

| # | Finding | Resolution |
|---|---|---|
| 1, 4 | Crash during rotation loses data; revoked member keeps access until commit | Revocation is one atomic call that stores new keys first and deletes the slot; re-encryption afterwards, resumable (§5.8) |
| 2 | Recovery could be requested for someone else's public access ID | Emergency code on the access sheet; without it no recovery; 72-hour waiting period with owner notice; old owner slot not auto-revoked (§5.9) |
| 3 | Entropy checks reject valid ciphertext | Removed; structural checks only (§7.4) |
| 5 | Eager rotation of current records only leaves history readable and costs history slots and quota | Rekey in place for current and history versions, no new history entries (§5.8); decision "re-encrypt all" |
| 6 | Recovery and multi-owner could not update other members' keyring entries | Keyring entries encrypted to members' public keys; escrow owner-class with signing key; multi-owner defined (§5.1, §5.6, §5.7) |
| 7 | login.psi has no groups | Staff rule via e-mail domain + no matriculation number (decision); `next` validation and single-use nonce (§6) |
| 8 | Cookie path is no boundary | `__Host-` cookie, origin documented as trusted base (§6) |
| 9 | Proxy logging, path pattern, redirect, headers | No request log for the path, `path: /datastore/`, redirect, headers set by the app (§11, §12) |
| 10 | Lockouts enable denial of service; IP behind proxy; NAT; junk vaults | Flat rate limits, forwarded IPs from the proxy, 30/h, join code (§6) |
| 11 | Pinning and version kill switch strand old apps | Pinned spare escrow key; reads/exports never blocked; standalone export page (§5.9, §8.3) |
| 12 | CSP blocks WASM | `'wasm-unsafe-eval'` (§9.3) |
| 13 | Rollback claims too strong | Persisted version state, no version reuse after tombstones, signed rosters, AAD on keyring; limits stated (§5.5) |
| 14 | Downgrade floor too low, server-chosen salt | Floor = defaults; salt/params pinned per access ID (§5.2) |
| 15 | 12-character passphrases vs. offline attack | Kept own passphrases (decision); stronger checks; risk stated in user guide (§5.2, §5.3) |
| 16 | Disk arithmetic, history purge, blocking I/O, pip deps without updates | 2 local backups, disk cap on quota sum, purge endpoint, read-only mode at 85 %, thread pool, Debian packages (§10.1, §11) |
| 17 | Typical mistakes in Claude-built apps | Storage/console/download scanning, `autosave`, no dialog replacement, SRI script tag instead of inlining (§8, §9) |
| 18 | Invite interception, unknown redeemer | 48 h default expiry, redemption shown to owners, keys renewed at redemption (§5.8) |
| 19 | Fake KDF responses | Removed; 96-bit access IDs (§3, §7.1) |
| 20 | Read-only limits, base64 size blow-up, rapid saves wipe history | Documented; binary records; 10-minute history floor (§5.4, §5.7, §7.3) |
| 21 | GDPR, HIBP to US service | The check goes through the faculty server; the service sees neither passphrase nor IP (§5.3, §16) |
| 22 | Access ID lost with browser storage | Access sheet (§3) |

### Round 2

Second adversarial review of the revised plan. Findings and what changed:

| # | Finding | Resolution |
|---|---|---|
| 1 | Server could forge keyring entries with its own content key, or present a self-made vault | Roster signs key commitments per epoch and for NK; clients check keyring keys against them; vault ID inside every wrapped slot blob and on the access sheet (§5.5, §5.6) |
| 2 | Unauthenticated public keys at renewal/redemption | Every slot has an `S` key; renewals signed with the previous key; automatic at redemption (§5.8) |
| 3 | Rekey could rewrite history undetectably; concurrent rekeys | Immutable per-version commitments; `If-Match` on old epoch (§5.5, §5.8) |
| 4 | Roster chain without hash link, numeric pins | Hash-chained, head hash pinned, compare-and-swap on POST; fresh-device limit stated (§5.6, §2) |
| 5 | Owner-vs-owner eviction; escrow omittable | One human owner in v1; rosters without escrow slot rejected (§5.6, §5.7) |
| 6 | Recovery code is a bearer credential; code-less fallback baseless; notice suppressible | 72 h waiting period even with code; no code-less path; notice derived from roster chain; founder acknowledgement (§5.9) |
| 7 | Escrow key compromise permanent for immutable libraries | Spare stored separately; response procedure; advisory banner (§5.9, §8.3) |
| 8 | localStorage pins forgeable/absent on `file://` | No TOFU; salt/params/access ID bound in AAD with floor and ceiling; rollback state MAC'd and keyed by access ID (§5.2, §5.5, §8.4) |
| 9 | Disk arithmetic; which operations work read-only | Separate backup disk, 70 % cap, explicit allow-list (§10.1, §12) |
| 10 | Per-ID limit is a lockout again; open enrollment default | Correct tokens never throttled, per-ID limit only per source IP; join code default; empty vaults purged (§6) |
| 11 | Remnants after revocation | `secure_delete`, backup window stated, client-side check before dropping old keys (§5.8) |
| 12 | Stale-epoch writers | `409 epoch_changed` with one automatic retry (§5.8) |
| 13 | Hostname permanence, dashboard as hash source, export without SRI, blank page offline, dialog overclaim | Open point on hostname; hashes in repo and `wds-verify`; export as a file; `onerror` fallback; wording fixed (§8, §16) |

Cut after review: fake KDF responses, lockouts, rotation lock (`423`), "theirs" inside `412`, gzip flag, "remember on
this device", versioned doc paths, NUL/chi-squared checks.

### Round 3 (client review)

Adversarial review of `client/`. Findings and what changed:

| # | Finding | Resolution |
|---|---|---|
| 1 | A founder adopting the key renewal of a faculty-added owner bricks the vault (chain rule rejects, server accepted) | Only an owner adopts its own renewal; the server refuses other owners' key changes on owner slots (PROTOCOL 6.3 (b) is for non-owner slots) (§5.7) |
| 2 | Owner slots could never be revoked, contradicting §5.9 step 4 | Decision in §5.7: an owner may revoke faculty-added owner slots, a faculty-added owner may revoke other owner slots; API, share dialog and tests |
| 3 | The escrow pin was enforced on every historical roster version; an escrow-key rotation would strand every old vault | Retired escrow sets valid for history, time limit for escrow-signed versions, owner-side migration in `maintain()` (§5.9) |
| 4 | Local rollback state not bound to scope, vault, access ID, slot; "cannot lower" overstated | State names its owner; wording weakened (§5.5) |
| 5 | Bundle exposed test hooks and the global hash-wasm; AMD loaders broke Argon2id | Bundle in one scope, private hash-wasm, hooks stripped (§8.4, §8.6) |
| 6 | `escrowPins` option could replace the pinned escrow keys in production | Ignored by builds that have pins (§5.9) |
| 7 | Session keys kept as raw bytes although WebCrypto could hold them | Non-extractable CryptoKeys for K_wrap, K_commit, K_state, K_id (§8.4) |
| 8 | Member labels trusted although any write member can write them | Shown as unverified, with slot IDs (§8.5) |
| 9 | Recovery acknowledgement asked again at every unlock | Remembered per access ID and slot (§5.9) |
| 10 | Vendor README pointed at a test that does not exist | Fixed, tarball integrity recorded |

### Final review of workflow A

Review of server, client and integration tests together. Findings handed to workflow B and how the code resolves them:

| # | Finding | Resolution |
|---|---|---|
| 1 | `cancelInvite()` removed an unredeemed but used invite without an epoch bump; the server answered `409 revocation_required` | A used invite is withdrawn by a revocation; `cancelInvite` falls back to it (§5.8) |
| 2 | The client checked fetched record envelopes against the scope's current `max_envelope_bytes` (reads and rekey) | Reads and rekey are bounded by the ceiling only (§5.4, §8.3) |
| 3 | In recovery mode the server checked only that one owner invite is added and nothing removed | The server accepts exactly what the client verifier accepts: same epoch and commitments, existing slots unchanged (§5.6, §5.9) |
| 4 | Record `PUT` compared only record bytes with `vault_bytes` and `scope_bytes` | Roster bytes count toward both quotas (§5.6) |
| 5 | The chain verifier accepted the escrow slot being replaced by a slot with a new ID | The escrow slot keeps its slot ID; server and client refuse a replacement (§5.6) |

`PROTOCOL.md` was brought in line with the code (unredeemed invite tokens, roster growth limits, escrow retirement, local
state fields, rekey answers).

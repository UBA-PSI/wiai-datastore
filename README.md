# WIAI Datastore

The WIAI Datastore keeps the data of small web apps that staff of the University of Bamberg have Claude Code or another AI assistant build for their own work, such as a grade overview or a time log. The app encrypts the data on the user’s device and stores it on the server of the Faculty of Information Systems and Applied Computer Sciences (WIAI). The server cannot read the content. The people who use the app then have their data on several devices, it is backed up, and they can share it with a stand-in or a small team. The service is free.

Start here (German and English): https://wiai.uni-bamberg.de/datastore/ · Dashboard for staff: https://wiai.uni-bamberg.de/datastore/dashboard

## What it is for

Staff who are not software developers build their own small web apps with Claude Code: a grade calculator, a time log, a reading list, a tool for one step of their own administrative work. Instead of a spreadsheet, they get an app with exactly the inputs, checks and overviews their own process needs. The app processes the data on the person’s own device, which suits data that is personal or confidential. Claude builds and tests the app with invented data in a test area of the service, so Claude does not see the real data unless someone pastes it, or a file exported from the app, into the chat.

Without the datastore the data stays in the browser the app runs in: it cannot move to a second computer, cannot be shared with a colleague, and is gone when someone clears the browser. With it, each person who uses the app gets a vault (their encrypted storage space in that app). The main uses:

1. **One person, several devices.** The person unlocks the same vault on each device.
2. **A stand-in.** The owner (the person who created the vault) invites the stand-in into the vault with the role “can edit” and revokes the access when it is no longer needed.
3. **A small team on the same data.** Everyone invited into a vault sees all of it. When two people change the same entry, the app never overwrites silently: it asks, and the version not kept stays in the history. Claude can make the app merge changes where possible.

Each entry has a history of earlier versions, the owner can put the whole vault back to the end of an earlier day, up to 30 days back, and an emergency code gets the owner back in after a forgotten passphrase. A vault holds 200 MB, and an app can have up to 50 vaults by default (details under [Limits](#limits)).

**What does not fit:** apps that collect the data of many people in one place (surveys, sign-up lists, votes, student submissions), because nobody can read across vaults; and anything the server would have to do by itself, such as sending e-mails, running scheduled jobs, serving public pages or searching across vaults.

## What the faculty can see

The official sentence that every app shows is: “Data is end-to-end encrypted; the faculty holds a recovery key for emergencies.” End-to-end encrypted means that the app encrypts the data on the user’s device before it sends it to the server. The server sees no names, texts or files. It knows by name only the staff who create and manage an app in the dashboard (with their university login). The people who use an app appear to it only as vaults without names: the server sees which app, how many entries and how large, when data is saved and read, how many people have access, and, for technical reasons, IP addresses, which it keeps only in memory to limit the number of requests. Whoever holds the faculty’s recovery key can technically decrypt every vault; it is used only in the recovery procedure with the emergency code (see “How it works” below).

## Getting started: build an app

You need a staff ID of the University of Bamberg and Claude Code or another AI assistant.

1. Open the [dashboard](https://wiai.uni-bamberg.de/datastore/dashboard), sign in with your university ID and choose “Neue App anlegen” (Create a new app): a name, a contact e-mail address, optionally a description.
2. Copy the “Text für Claude” (Text for Claude) from the dashboard into your conversation with Claude Code. It names your app ID and points Claude to the rules in [llms.txt](https://wiai.uni-bamberg.de/datastore/llms.txt).
3. Claude builds the app, or ports your existing one, and tests it with invented data in the public test area of the service (the sandbox), using the tool `wds-verify`. Claude never needs your join code.
4. Give the join code from the dashboard to the people who should use the app (with it, each of them creates their vault once), in person or by e-mail, together with a link to the [part for users](https://wiai.uni-bamberg.de/datastore/#nutzen) of the start page.

What Claude reads: [docs/site/llms.txt](docs/site/llms.txt), [integration.md](docs/site/integration.md) (script tag, Content-Security-Policy, API, a complete example) and, for an existing app, [porting.md](docs/site/porting.md). The example app is [examples/zeit-notizen](examples/zeit-notizen).

## Moving an existing app

An app that kept its data in the browser can move to the datastore without losing that data. In the dashboard you do the same as for a new app: create it, copy the text for Claude, hand out the join code. Claude changes the app so that it keeps its data in the datastore, and adds a step that takes the old data over (the library call `store.migrateLocal`). When an owner opens the new version for the first time, the app offers to copy the old entries into the vault and deletes the browser copy only after the owner confirms, at the next start.

Tell your users one thing: open the new version the way they opened the old one (the same file in the same place, or the same web address). A browser keeps the data of every address separately, so a copy in another folder finds nothing to take over.

## Limits

There is no setting to choose when you create an app. The defaults:

| Limit | Default | The operator can raise it to |
|---|---|---|
| Largest file or entry | 10 MB | 25 MB |
| Storage per vault, older versions and daily states included | 200 MB | 1 GB |
| Older versions kept per entry | 10 | 50 |
| Daily states of the vault (the state at the end of each day on which something changed) | 30 days | fixed |
| Vaults per app (invited people need none of their own) | 50 | 500 |
| Storage of the whole app | 2 GB | 10 GB |

The admins of an app change its limits on the dashboard, up to the maximum; beyond that, ask the operator. When a vault runs short of space, the server drops the oldest daily states before it refuses a save.

What you can change yourself is the join code. Only people who know it can create a vault, and “Neuen Code erzeugen” (Generate new code) in the dashboard replaces it: the old code then stops working for new vaults, while existing vaults and their members stay.

## For the people who use an app

Users need a join code once, a passphrase of their own (at least 12 characters) and the access sheet that the app shows after the vault is created. For an owner the sheet holds the emergency code, the only way back after a lost passphrase. Nobody can reset a passphrase. A person who was invited into someone else’s vault redeems an invite code instead of a join code and has no emergency code; if they forget the passphrase, the owner invites them again.

To go back to an earlier day, the owner opens the [export and restore page](https://wiai.uni-bamberg.de/datastore/export/) of the service, unlocks the vault and picks a day, up to 30 days back. The page shows what would change, and after the owner confirms, it writes the old values as new versions, so other devices see ordinary changes and the restore can be undone. Apps need no change for this, even those built with version 1.0.0 of the library.

The guide for users is on the [start page](https://wiai.uni-bamberg.de/datastore/) of the service and, with more detail, at [users.de.md](docs/site/users.de.md) and [users.en.md](docs/site/users.en.md).

## For developers

The rest of this page is for people who want to check how the service works or run it.

### How it works

- A client library, loaded with a fixed Subresource Integrity hash. The browser refuses any other file, so a compromised server cannot hand an app a different library. Released versions never change.
- End-to-end encryption in the browser (Argon2id for the passphrase, keys that never leave the browser). The server stores ciphertext and checks only its format.
- Vaults and members: every user has a vault; owners invite others with the role “can edit” or “read only”, and revoking a member re-encrypts the vault. A signed roster lets every member check who has access.
- History and daily states: the server keeps the last versions of each record and, for 30 days, the version that was current at the end of each day. Because each version is bound to its number, the server cannot roll a vault back by itself; the owner’s browser reads the old versions, decrypts them and writes them again.
- Recovery through the faculty: each vault also wraps its key for the faculty’s escrow key. With the emergency code from the access sheet, the operator can restore access after a 72-hour waiting period, during which the vault shows the request and its owner can cancel it. Whoever holds the escrow private key could decrypt every vault, so the longer privacy texts say so.
- One dashboard where staff register an app and get everything Claude needs.

Not covered: a malicious app (it runs in the same page as the dialogs and could read the passphrase), weak passphrases beyond the library’s checks, and traffic analysis. Details: [PROTOCOL.md](PROTOCOL.md) (wire format), [PLAN.md](PLAN.md) (design and threat model), [SECURITY.md](SECURITY.md) (reporting a vulnerability).

### Checking an app by hand

Claude runs `wds-verify` for you; you need it only to check an app by hand.

```sh
git clone https://github.com/UBA-PSI/wiai-datastore && cd wiai-datastore
(cd tools && npm install && npx playwright install chromium)        # Node >= 22
node tools/wds-verify.mjs path/to/app.html --target sandbox          # the real library against the sandbox
```

### For operators and contributors

- Running the service: [docs/site/operator.md](docs/site/operator.md) (escrow keys, recovery, limits, daily states, read-only mode, deploy, backups, the sandbox). Server details: [server/README.md](server/README.md); library details: [client/README.md](client/README.md); tools: [tools/README.md](tools/README.md).
- Local setup:

```sh
uv venv --python 3.13 .venv
uv pip install --python .venv starlette==0.46.1 uvicorn==0.32.0 pynacl==1.5.0   # the Debian 13 package versions
(cd client && npm install)                                                       # Node >= 22
node client/build.mjs                                                            # client/dist
```

The venv is for local tests only (the test server listens on localhost). The pins match the *version numbers* of the Debian 13 packages on the production VM (`python3-starlette 0.46.1-3+deb13uN`), so the tests run against the API the server really uses. They do not match the *patch level*: Debian backports security fixes into those packages, the PyPI wheels installed here do not have them. Scanners such as `pip-audit` therefore report advisories for this venv that do not apply to production. Production is covered by the inventory scan of the VM and the Debian security tracker. After each Debian point release, compare the pins with `apt-cache policy python3-starlette python3-uvicorn python3-nacl` on the VM. Do not raise the pins past what Debian ships, or the tests stop mirroring production.

- Tests, one suite at a time: `scripts/test-server.sh`, `scripts/test-client.sh`, `scripts/test-tools.sh`, `scripts/test-integration.sh` (real server, Chromium, Firefox and WebKit), `scripts/test-examples.sh`.
- The server serves `docs/site` at `/datastore/docs/` and `/datastore/llms.txt` and fills in the current script tag and hash at request time (`server/wds_server/docs.py`). The landing page for staff and app users (`landing.de.html`, `landing.en.html`, `landing.css` in `docs/site`) is served at `/datastore/` (German) and `/datastore/en`; the dashboard is at `/datastore/dashboard`.

#### Verify the served library

```sh
curl -s https://wiai.uni-bamberg.de/datastore/client/wds-1.1.0.js | openssl dgst -sha384 -binary | openssl base64 -A
cat client/dist/hashes.json
```

The first value, with `sha384-` in front, must equal the `sri` entry in [client/dist/hashes.json](client/dist/hashes.json) and the `integrity` attribute of every app’s script tag. To check that the file was built from these sources, run `node client/build.mjs` with the pins of `client/escrow-pins.json` and compare the bytes. `wds-verify` does the tag check for an app.

## License and authorship

MIT, see [LICENSE](LICENSE). The bundled Argon2 implementation (hash-wasm, `client/vendor/`) is MIT-licensed as well.

Built by [Dominik Herrmann](https://psi.uni-bamberg.de/), [Faculty of Information Systems and Applied Computer Sciences (WIAI)](https://www.uni-bamberg.de/wiai/), University of Bamberg.

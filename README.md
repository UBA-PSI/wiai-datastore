# WIAI Datastore

Encrypted storage for small web apps that process their data only in the browser of the person using them, run by the Faculty of Information Systems and Applied Computer Sciences (WIAI) at the University of Bamberg. The app adds one script tag, encrypts everything in the browser and keeps it on the faculty’s server, which stores the data but sees no content.

Service: https://wiai.uni-bamberg.de/datastore/ · For users of the apps: https://uba-psi.github.io/wiai-datastore/

## What it is for

People at the faculty who are not software developers build their own small web apps with Claude Code: a grade calculator, a time log, a reading list, a tool for one step of their own administrative work. Such an app is one HTML file, and the processing happens on the person’s own device. That suits data that is personal or confidential. Claude builds and tests the app with invented data in a public sandbox (a test area of the service), so it never comes into contact with the real data, as long as nobody pastes real data or export files into the chat. Instead of a spreadsheet, a person gets an app with exactly the inputs, checks and overviews their own process needs.

Without the datastore the data stays in the browser the app runs in: it cannot move to a second computer, cannot be shared with a colleague, and is gone when someone clears the browser. With it, each person who creates one with the join code gets a vault (their encrypted storage space in that app), and the two main uses are:

1. **One person, several devices.** The person unlocks the same vault with the same access ID and passphrase on each device.
2. **A stand-in.** The owner invites the stand-in into the vault with the role “can edit” and revokes the access when it is no longer needed.

A small team can also work on the same data: everyone invited into a vault sees all of it. Several people can just as well use the same app with separate data, each in a vault of their own. When two people change the same entry, the library never overwrites silently: it asks, and the version not kept stays in the history. To make such questions rare, the app keeps its data in small records (a list of entries rather than one big document) and merges changes where it can; Claude programs that when asked.

What the service adds on top: the data is reachable from several devices, each entry has a history of earlier versions, the owner can put the whole vault back to the end of an earlier day, up to 30 days back, and an emergency code gets the owner back in after a forgotten passphrase.

**What does not fit:** apps that collect the data of many people in one place (surveys, sign-up lists, votes, student submissions), because nobody can read across vaults; and anything the server would have to do by itself, such as sending e-mails, running scheduled jobs, serving public pages or searching across vaults.

## What the faculty can see

The official sentence that every app shows is: “Data is end-to-end encrypted; the faculty holds a recovery key for emergencies.” The server sees no names, texts or files. It knows by name only the staff who create and manage an app in the dashboard (with their university login). The people who use an app appear to it only as vaults without names: the server sees which app, how many entries and how large, when data is saved and read, how many people have access, and, technically, IP addresses, which it uses in memory only to limit requests. The recovery key and its limits are explained under “How it works” below.

## Getting started: build an app

You need a staff account of the University of Bamberg and Claude Code (or another coding assistant).

1. Open the [dashboard](https://wiai.uni-bamberg.de/datastore/), sign in with your university ID and choose “Neue App anlegen” (Create a new app): a name, a contact e-mail address, optionally a description.
2. Copy the “Text für Claude” (Text for Claude) from the dashboard into your conversation with Claude Code. It names your app ID and points Claude to the rules in [llms.txt](https://wiai.uni-bamberg.de/datastore/llms.txt).
3. Claude builds the app, or ports your existing one, and tests it with `wds-verify` against the public sandbox. Claude never needs your join code.
4. Give the join code from the dashboard to the people who should use the app, in person or by e-mail, together with the [user guide](https://uba-psi.github.io/wiai-datastore/).

What Claude reads: [docs/site/llms.txt](docs/site/llms.txt), [integration.md](docs/site/integration.md) (script tag, Content-Security-Policy, API, a complete example) and, for an existing app, [porting.md](docs/site/porting.md). The example app is [examples/zeit-notizen](examples/zeit-notizen).

Claude runs the following for you; you need it only to check an app by hand.

```sh
git clone https://github.com/UBA-PSI/wiai-datastore && cd wiai-datastore
(cd tools && npm install && npx playwright install chromium)        # Node >= 22
node tools/wds-verify.mjs path/to/app.html --target sandbox          # the real library against the sandbox
```

## Moving an existing app

An app that kept its data in the browser can move to the datastore without losing that data. In the dashboard you do the same as for a new app: create it, copy the text for Claude, hand out the join code. Claude changes the storage code and adds one library call (`store.migrateLocal`) that takes the old data over. When an owner opens the new version for the first time, the app offers to copy the old entries into the vault and deletes the browser copy only after the owner confirms, at the next start.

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

If you need more, ask the operator; the dashboard shows the limits but does not change them. When a vault runs short of space, the server drops the oldest daily states before it refuses a save. The other decision is about the join code. Only people who know it can create a vault, and “Neuen Code erzeugen” (Generate new code) replaces it: the old code then stops working for new vaults, while existing vaults and their members stay. Nothing else needs deciding.

## For the people who use an app

Users need a join code once, a passphrase of their own (at least 12 characters) and the access sheet that the app shows after the vault is created. For an owner the sheet holds the emergency code, the only way back after a lost passphrase. Nobody can reset a passphrase. A person who was invited into someone else’s vault redeems an invite code instead of a join code and has no emergency code; if they forget the passphrase, the owner invites them again.

To go back to an earlier day, the owner opens the [export and restore page](https://wiai.uni-bamberg.de/datastore/export/) of the service, unlocks the vault and picks a day, up to 30 days back. The page shows what would change, and after the owner confirms, it writes the old values as new versions, so other devices see ordinary changes and the restore can be undone. Apps need no change for this, also those built with library 1.0.0.

The guide for users is on the [project page](https://uba-psi.github.io/wiai-datastore/) and, with more detail, at [users.de.md](docs/site/users.de.md) and [users.en.md](docs/site/users.en.md).

## How it works

- A client library, loaded with a fixed Subresource Integrity hash. The browser refuses any other file, so a compromised server cannot hand an app a different library. Released versions never change.
- End-to-end encryption in the browser (Argon2id for the passphrase, keys that never leave the browser). The server stores ciphertext and checks only its format.
- Vaults and members: every user has a vault; owners invite others with the role “can edit” or “read only”, and revoking a member re-encrypts the vault. A signed roster lets every member check who has access.
- History and daily states: the server keeps the last versions of each record and, for 30 days, the version that was current at the end of each day. Because each version is bound to its number, the server cannot roll a vault back by itself; the owner’s browser reads the old versions, decrypts them and writes them again.
- Recovery through the faculty: each vault also wraps its key for the faculty’s escrow key. With the emergency code from the access sheet, the operator can restore access after a 72-hour waiting period, during which the vault shows the request and its owner can cancel it. Whoever holds the escrow private key could decrypt every vault, so the longer privacy texts say so.
- One dashboard where staff register an app and get everything Claude needs.

Not covered: a malicious app (it runs in the same page as the dialogs and could read the passphrase), weak passphrases beyond the library’s checks, and traffic analysis. Details: [PROTOCOL.md](PROTOCOL.md) (wire format), [PLAN.md](PLAN.md) (design and threat model), [SECURITY.md](SECURITY.md) (reporting a vulnerability).

## For operators and contributors

- Running the service: [docs/site/operator.md](docs/site/operator.md) (escrow keys, recovery, limits, daily states, read-only mode, deploy, backups, the sandbox). Server details: [server/README.md](server/README.md); library details: [client/README.md](client/README.md); tools: [tools/README.md](tools/README.md).
- Local setup:

```sh
uv venv --python 3.13 .venv
uv pip install --python .venv starlette==0.46.1 uvicorn==0.32.0 pynacl==1.5.0   # the Debian 13 package versions
(cd client && npm install)                                                       # Node >= 22
node client/build.mjs                                                            # client/dist
```

- Tests, one suite at a time: `scripts/test-server.sh`, `scripts/test-client.sh`, `scripts/test-tools.sh`, `scripts/test-integration.sh` (real server, Chromium, Firefox and WebKit), `scripts/test-examples.sh`.
- The server serves `docs/site` at `/datastore/docs/` and `/datastore/llms.txt` and fills in the current script tag and hash at request time (`server/wds_server/docs.py`). The user page in `pages/` is published to GitHub Pages.

### Verify the served library

```sh
curl -s https://wiai.uni-bamberg.de/datastore/client/wds-1.1.0.js | openssl dgst -sha384 -binary | openssl base64 -A
cat client/dist/hashes.json
```

The first value, with `sha384-` in front, must equal the `sri` entry in [client/dist/hashes.json](client/dist/hashes.json) and the `integrity` attribute of every app’s script tag. To check that the file was built from these sources, run `node client/build.mjs` with the pins of `client/escrow-pins.json` and compare the bytes. `wds-verify` does the tag check for an app.

## License and authorship

MIT, see [LICENSE](LICENSE). The bundled Argon2 implementation (hash-wasm, `client/vendor/`) is MIT-licensed as well.

Built by [Dominik Herrmann](https://psi.uni-bamberg.de/), [Faculty of Information Systems and Applied Computer Sciences (WIAI)](https://www.uni-bamberg.de/wiai/), University of Bamberg.

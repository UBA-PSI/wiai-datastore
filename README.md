# WIAI Datastore

Encrypted storage for small single-file web apps, run by the Faculty of Information Systems and Applied Computer Sciences (WIAI) at the University of Bamberg. An app adds one script tag and keeps its data on the faculty’s server, which only ever receives ciphertext.

Service: https://wiai.uni-bamberg.de/datastore/ · For users of the apps: https://uba-psi.github.io/wiai-datastore/

## Problem

People at the faculty who are not software developers now build their own small web apps with Claude Code: a grade calculator, a time log, a reading list. Such an app is one HTML file, and it keeps its data in the browser it runs in. That data cannot move to a second computer, cannot be shared with a colleague, and is gone when someone clears the browser. Giving every app its own server is not an answer: nobody would run, patch and back up dozens of them.

## Desired solution

One storage service that the faculty runs for all of these apps. The app stays a single HTML file that opens from disk, from a web server or in Electron. Data is encrypted in the browser before it is sent, so the server never sees names, texts or files. Each person gets a vault, can share it with others, and can get access back after forgetting the passphrase.

## Approach

- A client library, loaded with a fixed Subresource Integrity hash. The browser refuses any other file, so a compromised server cannot hand an app a different library. Released versions never change.
- End-to-end encryption in the browser (Argon2id for the passphrase, keys that never leave the browser). The server stores ciphertext and checks only its format.
- Vaults and members: every user has a vault; owners invite others with the role “can edit” or “read only”, and revoking a member re-encrypts the vault. A signed roster lets every member check who has access.
- Recovery through the faculty: each vault also wraps its key for the faculty’s escrow key. With the emergency code from the access sheet, the operator can restore access after a 72-hour waiting period, during which the vault shows the request and its owner can cancel it. Whoever holds the escrow private key could decrypt every vault, so the longer privacy texts say so. The short sentence that every app must show is: “Data is end-to-end encrypted; the faculty holds a recovery key for emergencies.”
- One dashboard where staff register an app and get everything Claude needs.

Not covered: a malicious app (it runs in the same page as the dialogs and could read the passphrase), weak passphrases beyond the library’s checks, and traffic analysis. Details: [PROTOCOL.md](PROTOCOL.md) (wire format), [PLAN.md](PLAN.md) (design and threat model), [SECURITY.md](SECURITY.md) (reporting a vulnerability).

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

The defaults cover normal apps, and there is no setting to choose when you create one:

| Limit | Default | The operator can raise it to |
|---|---|---|
| Largest file or entry | 10 MB | 25 MB |
| Storage per vault, older versions included | 200 MB | 1 GB |
| Older versions kept per entry | 10 | 50 |
| Vaults per app (invited people need none of their own) | 50 | 500 |
| Storage of the whole app | 2 GB | 10 GB |

If you need more, ask the operator; the dashboard shows the limits but does not change them. The other decision is about the join code. Only people who know it can create a vault, and “Neuen Code erzeugen” (Generate new code) replaces it: the old code then stops working for new vaults, while existing vaults and their members stay. Nothing else needs deciding.

## For the people who use an app

Users need a join code once, a passphrase of their own (at least 12 characters) and the access sheet that the app shows after the vault is created. For an owner the sheet holds the emergency code, the only way back after a lost passphrase. Nobody can reset a passphrase. A person who was invited into someone else’s vault redeems an invite code instead of a join code and has no emergency code; if they forget the passphrase, the owner invites them again. The guide for users is on the [project page](https://uba-psi.github.io/wiai-datastore/) and, with more detail, at [users.de.md](docs/site/users.de.md) and [users.en.md](docs/site/users.en.md).

## For operators and contributors

- Running the service: [docs/site/operator.md](docs/site/operator.md) (escrow keys, recovery, limits, read-only mode, deploy, backups, the sandbox). Server details: [server/README.md](server/README.md); library details: [client/README.md](client/README.md); tools: [tools/README.md](tools/README.md).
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
curl -s https://wiai.uni-bamberg.de/datastore/client/wds-1.0.0.js | openssl dgst -sha384 -binary | openssl base64 -A
cat client/dist/hashes.json
```

The first value, with `sha384-` in front, must equal the `sri` entry in [client/dist/hashes.json](client/dist/hashes.json) and the `integrity` attribute of every app’s script tag. To check that the file was built from these sources, run `node client/build.mjs` with the pins of `client/escrow-pins.json` and compare the bytes. `wds-verify` does the tag check for an app.

## License and authorship

MIT, see [LICENSE](LICENSE). The bundled Argon2 implementation (hash-wasm, `client/vendor/`) is MIT-licensed as well.

Built by [Dominik Herrmann](https://psi.uni-bamberg.de/), [Faculty of Information Systems and Applied Computer Sciences (WIAI)](https://www.uni-bamberg.de/wiai/), University of Bamberg.

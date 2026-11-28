# CLAUDE.md

Notes for Claude Code working on this repository. What the system is and why: [PLAN.md](PLAN.md). The wire format: [PROTOCOL.md](PROTOCOL.md); it wins over PLAN.md for byte-level and HTTP details.

## Layout

```
client/        browser library: src/wds-core.js (protocol, crypto), src/wds-ui.js (dialogs, WDS.connect), vendor/ (Argon2id)
               build.mjs -> dist/wds-<version>.js + .sri + hashes.json; test/ (node tests, Playwright)
server/        wds_server/ (Starlette app, SQLite, dashboard; dashboard texts in texts.py, text for Claude in prompt.py), tests/
tools/         wds-verify.mjs (smoke test for apps) with lib/, wds-keygen.mjs, wds-recover.mjs
docs/site/     the documentation the service serves: llms.txt, integration.md, porting.md, users.de.md, users.en.md, operator.md, export.html
examples/      zeit-notizen (example app) and the test of the code blocks in integration.md and porting.md
pages/         the GitHub Pages site for end users (static HTML and CSS, German index.html, English en.html), published by .github/workflows/pages.yml on every push to main that touches pages/; keep it in step with users.*.md and the privacy sentence
scripts/       test-server.sh, test-client.sh, test-tools.sh, test-integration.sh, test-examples.sh
```

## Build and test

```sh
node client/build.mjs            # rebuilds client/dist from client/src
scripts/test-server.sh           # server unit tests (needs .venv, see README)
scripts/test-client.sh           # node tests, then Playwright (SKIP_BROWSER=1: node tests only)
scripts/test-tools.sh
scripts/test-integration.sh      # real server, Chromium, Firefox, WebKit; WDS_BROWSERS=chromium for one
scripts/test-examples.sh
```

Run one suite at a time. Never start two Playwright suites at once: they get in each other’s way and the failures look like real bugs.

## Rules

- This repository is public (UBA-PSI/wiai-datastore, MIT). No internal hostnames or IP addresses, no personal e-mail addresses, no keys or tokens, no scope IDs of trials. Before handing work over, run `scripts/check-public.sh` where it exists (a local check, not part of the repository).
- Library versions are frozen once released (`node client/build.mjs --freeze`): their bytes and SRI hash never change, because apps embed the hash. A change to the library means a new version number in `client/package.json`; old versions stay in `client/dist`.
- The served docs live in `docs/site` and are read on every request by `server/wds_server/docs.py`, which fills in placeholders such as `{{script_tag}}`, `{{sri}}`, `{{csp}}` and `{{base}}`. A change of the Content-Security-Policy touches `docs.csp_policy` and `tools/lib/static-checks.mjs` (`CSP_TEMPLATE`) together.
- The official privacy sentence is in `server/wds_server/prompt.py` (`PRIVACY_EN`, `PRIVACY_DE`) and is repeated word for word in llms.txt, integration.md, users.*.md and pages/; `server/tests/test_docs.py` checks the served copies.
- Keep the core small and independent of any one app. Edge cases of a single app belong in that app, written by its developer’s Claude; do not add options for them.
- Code, identifiers and developer documents in English. Dashboard, privacy page and end-user texts in German and English, German with “Sie”, plain and short. No dates or time estimates in documents, no emojis.

## PLAN.md and IMPLEMENTATION-LOG.md

PLAN.md describes the system as it is built; when the code changes, change PLAN.md with it, in place. IMPLEMENTATION-LOG.md is append-only: each round of work adds a section at the end (decisions, what was fixed, what was rejected and why, operator notes, test counts). Do not rewrite earlier rounds.

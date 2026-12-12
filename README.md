# ISALIN Secure Filipino to Baybayin Access Control System

ISALIN lets administrators manage accounts, content, and analytics; editors review submitted translations and maintain the character guide, Word of the Day, and quiz content; contributors save translations and submit entries for review; and users save and favorite their own translation history and track quiz progress while the service layer blocks IDOR, self-approval, unauthorized role changes, and token tampering.

## Key Features

- **Filipino ↔ Baybayin Translator:** Live transliteration with `virama` / `drop` final-consonant modes, reverse `Baybayin → Filipino` mode, syllable breakdown, pop-up Baybayin keyboard, and PNG card export.
- **Dictionary Lookup & Audio Pronunciation:** Look up word definitions and example usage via the Wiktionary REST API (with Free Dictionary API fallback) and play Tagalog/Filipino pronunciation via Text-to-Speech (`app/api_client.py`).
- **Daily Word of the Day:** Automatically rotates daily across custom editor entries and built-in vocabulary, with midnight refresh.
- **Image OCR:** Extract Filipino text from uploaded images and send it to the translator.
- **Camera scan:** Capture a page from the browser camera; the live preview stays hidden until opened.
- **Learning & Practice:** Interactive Baybayin vowel/consonant chart with pronunciation audio, 4-choice practice quiz with saved scores, and translation favorites/history.

## Track and Project Context

- **Track:** B1. This IAS project adds authentication, access control, audit, encryption, tests, and security documentation to the existing CCCS 106 Flet learning app.
- **Submission:** Individual submission with instructor consent, as reported by the student. Attach the actual consent and student identity evidence in the course submission.
- **Organization:** A fictional school learning group. All included accounts and records are synthetic.
- **SDGs:** SDG 4 (Quality Education) is relevant because the app supports language learning. SDG 16 (Peace, Justice, and Strong Institutions) is relevant because protected actions are permission-checked and audited.

## Roles

| Role | Permissions (`app/rbac.py`) | Allowed work |
|---|---|---|
| `admin` | All 16 permissions (`user:*`, `translation:*`, `review:*`, `glossary:*`, `audit:*`) | Full access: manage accounts and roles, view analytics, read/verify the audit trail, manage guide/Word of the Day/quiz content, approve/delete reviews, and manage own translations |
| `editor` | `translation:read`, `review:read`, `review:approve`, `review:delete`, `glossary:create`, `glossary:read`, `glossary:update`, `glossary:delete` | Read translations and review requests, approve/reject another user's request, delete review requests, and manage guide, Word of the Day, and quiz content |
| `auditor` | `audit:read`, `audit:verify` | Read and verify the tamper-evident audit trail without managing application data |
| `contributor` | `translation:create`, `translation:read`, `translation:update`, `translation:delete`, `review:create`, `glossary:read` | Create, read, update, favorite, and delete own translations; submit translations for review; read the public guide and save practice quiz scores |
| `user` | `translation:create`, `translation:read`, `translation:update`, `translation:delete`, `glossary:read` | Create, read, update, favorite, and delete own translations; read the public guide and save practice quiz scores |
| `guest` *(unauthenticated)* | Public UI only (no DB role) | Translate text, scan images, use the Baybayin chart/keyboard, look up word meanings/audio, and try the practice quiz without saving history |

## Run Locally

Requires Python 3.12 or newer and SQLite (included with Python).

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Replace all sample values in `.env` with fresh secrets before running. Generate a Fernet key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Generate `JWT_SECRET` and `AUDIT_KEY` using Python's `secrets` module. Set a unique `ADMIN_USERNAME` and an `ADMIN_PASSWORD` of at least 12 characters and at most 72 UTF-8 bytes.

Initialize the schema and fictional accounts. The script prompts for administrator credentials if they are not set in the environment. It prints generated demo-user passwords only on first creation; store those outside the repository.

```powershell
python -m data.seed_demo
python -m app.main
# Or run the Flet web UI:
flet run --web --port 8000 flet_app.py
```

If admin sign-in does not work, run `python -m app.diagnostics` from this same project folder. It prints the selected database path and non-secret status checks for the configured admin account, password match, lock status, and token setup.

For a web deployment, set `DB_PATH`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `JWT_SECRET`, `AUDIT_KEY`, and `FERNET_KEY` in the hosting environment. Use a persistent disk for `DB_PATH`; ephemeral storage recreates the database and account data on every deploy. The web startup creates the configured admin account if it is absent and keeps it active.

Demo usernames seeded by `data/seed_demo.py` are `magsaysay_t1` (`user`), `delacruz_t2` (`contributor`), and `santos_rev` (`editor`); their generated passwords are printed once by the seed command. The admin username is the value of `ADMIN_USERNAME`.

Run tests and scans:

```powershell
python -m pytest -q
python -m bandit -r . -x .\tests,.\.venv,test_baybayin.py -f txt -o security\bandit_report.txt
python -m pip_audit -r requirements.txt
python -m app.db verify-audit
python tools/check_layers.py
python tools/trace_check.py docs/testing/requirements.csv docs/testing/test_cases.csv
python tools/pm_toolkit.py risk docs/planning/risks.csv
```

Create and restore a backup:

```powershell
python -m app.db backup backups\isalin.db
python -m app.db restore backups\isalin.db data\isalin-restored.db
```

## Data and Security Summary

The application stores accounts and role permissions, translations, public glossary records, review requests, audit events, and revoked token IDs in SQLite. Reviewer notes are Fernet-encrypted. Password hashes use bcrypt. Role and ownership checks are performed in `app/services.py` (using `@require()` decorators from `app/rbac.py` and a clean service facade so `flet_app.py` has no direct database, auth, or RBAC imports); the Flet interface is not the authorization boundary. A signed audit-head sidecar accompanies the SQLite chain and must be retained with backups.

IAS assignment documents are collected in `docs/`: the [RBAC gate check](docs/rbac_gate_check.md), [security design](docs/security_design.md), [threat model and risks](docs/threat_model_and_risks.md), [policy and compliance](docs/policy_and_compliance.md), [business impact and recovery](docs/bia_and_recovery.md), [test and penetration report](docs/test_and_pentest_report.md), [development log](docs/dev_log.md), and [contribution and AI statement](docs/contribution_and_ai_statement.md). Review the evidence gaps in these documents and add the actual team, manual test, peer test, and recording details before submission.

## Known Limitations and Evidence Status

- The full SQLite database is not encrypted by the application. Protect the database and backups with host file permissions and encrypted storage.
- This local prototype has no MFA, remote monitoring, or distributed IP-based rate limiting.
- The login lock is per account. A classroom peer test and the recorded demo remain external course tasks.
- `security/bandit_report.txt` records the 2026-12-12 scan: 0 High, 0 Medium, 7 Low findings; dispositions are in `docs/test_and_pentest_report.md`. `security/pip_audit.txt` records the 2026-12-12 dependency audit with no known vulnerabilities found. Re-run both after final changes.
- No real student or personal information belongs in this demo.

## Sources and Acknowledgments

| Source | What informed this project |
|---|---|
| [Python sqlite3 documentation](https://docs.python.org/3/library/sqlite3.html) | Bound parameters, SQLite connections, and online backup API |
| [OWASP Top 10:2021](https://top10.owasp.org/2021/) | Broken access control, cryptographic failures, injection, authentication, and audit risk names used in the mapping |
| [PyJWT documentation](https://pyjwt.readthedocs.io/en/stable/) | Signed token encoding, fixed algorithm verification, and expiry handling |
| [Cryptography Fernet documentation](https://cryptography.io/en/stable/fernet/) | Authenticated encryption for private review notes |
| [National Privacy Commission, Data Privacy Act](https://privacy.gov.ph/data-privacy-act-/) | Educational mapping to RA 10173 principles and security measures |

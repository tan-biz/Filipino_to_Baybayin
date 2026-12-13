# ISALIN Secure Filipino to Baybayin Access Control System

ISALIN is a Filipino and Baybayin learning application built with Python and Flet. It combines transliteration and learning tools with user accounts, role based access control, protected translation and review workflows, audit logging, and SQLite storage.

## Project Demo

[Watch the ISALIN video demo on YouTube](https://youtu.be/4HmX7jsWr_Q?si=5-VblxXZtC9maWGh)

## Features

- **Filipino ↔ Baybayin translator:** Live transliteration, reverse transliteration, `virama` and `drop` final consonant modes, syllable breakdown, an on screen Baybayin keyboard, and PNG card export.
- **Dictionary and pronunciation:** Looks up definitions and examples through the Wiktionary REST API, with the Free Dictionary API as a fallback. Text to speech is provided through `app/api_client.py`.
- **Word of the Day:** Rotates through built in vocabulary and custom editor entries, with a daily refresh.
- **Image OCR:** Extracts text from uploaded images for translation using OpenCV and Tesseract through Pytesseract.
- **Camera scan:** Captures a page using the browser camera.
- **Learning and practice:** Baybayin chart, pronunciation audio, four choice quiz, saved quiz scores, and translation history and favorites.
- **Protected workflows:** Services enforce account permissions and ownership checks for translations, reviews, glossary, quiz content, and audit records.

## Roles

Permissions are defined in [`app/rbac.py`](app/rbac.py). The administrator role has all 16 configured permissions.

| Role | Access summary |
|---|---|
| `admin` | Manage accounts and roles, view analytics, read and verify audit records, manage learning content, reviews, and translations. |
| `editor` | Read translations and review requests, approve or reject reviews, and manage the character guide, Word of the Day, and custom quiz questions. |
| `auditor` | Read and verify the tamper evident audit trail. |
| `contributor` | Create and manage their own translations, submit translations for review, read the public guide, and save quiz scores. |
| `user` | Create and manage their own translations, read the public guide, and save quiz scores. |
| `guest` | Use public learning and translation features without saving account history. Guests have no database role. |

## Run Locally

Requires Python 3.12 or newer. SQLite is included with Python.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and replace every sample value before launching. Do not commit the populated `.env` file. Generate a Fernet key with:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set a unique `ADMIN_USERNAME` and `ADMIN_PASSWORD`. The password must have at least 12 characters and no more than 72 UTF-8 bytes. Set strong random values for `JWT_SECRET` and `AUDIT_KEY` as well.

Launch the application from the repository root:

```powershell
python -m app.main
```

Or run the Flet web UI locally:

```powershell
flet run --web --port 8000 flet_app.py
```

At startup, the application initializes its schema and creates or activates the configured administrator account if needed. `data/seed_demo.py` currently contains sample data definitions but does not provide a runnable demo-account seeding command; no demo user passwords are supplied by this repository.

If administrator sign in fails, run `python -m app.diagnostics` from the repository root. It reports the selected database path and non secret status checks for the configured admin account, password match, lock state, and token setup.

For a web deployment, set `DB_PATH`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `JWT_SECRET`, `AUDIT_KEY`, and `FERNET_KEY` in the hosting environment. Use persistent storage for `DB_PATH`; ephemeral storage will lose the database and account data when the deployment restarts. Protect all secrets and database backups.

## Checks and Maintenance

Run the automated tests and static checks from the repository root:

```powershell
python -m pytest -q
python -m bandit -r . -x .\tests,.\.venv,test_baybayin.py -f txt -o security\bandit_report.txt
python -m pip_audit -r requirements.txt
python -m app.audit verify
python tools/check_layers.py
python tools/trace_check.py docs/testing/requirements.csv docs/testing/test_cases.csv
python tools/pm_toolkit.py risk docs/planning/risks.csv
```

`python tools/check_layers.py` checks imports in `flet_app.py`: the UI must import `app.services` and must not directly import `app.auth`, `app.db`, or `app.rbac`. Its result applies to that check only; it does not validate every Python file in the repository.

Create and restore a database backup:

```powershell
python -m app.db backup backups\isalin.db
python -m app.db restore backups\isalin.db data\isalin-restored.db
```

Keep the SQLite database and its `.audit-head` sidecar together when backing up or restoring. Audit verification uses the configured audit key.

## Data and Security

ISALIN stores accounts, role assignments, translations, glossary entries, review requests, quiz content and scores, and audit events in SQLite. Passwords are bcrypt hashed. Reviewer notes are Fernet encrypted. Role checks and ownership enforcement happen in `app/services.py`; hiding a control in the Flet interface is not an authorization boundary. A signed audit head accompanies the audit chain. The application does not encrypt the full SQLite database, so protect the database, sidecar, secrets, and backups using host level access controls and encrypted storage.

The `docs/` folder contains the assignment and engineering documentation, including the [RBAC gate check](docs/rbac_gate_check.md), [security design](docs/security_design.md), [threat model and risks](docs/threat_model_and_risks.md), [policy and compliance](docs/policy_and_compliance.md), [business impact and recovery](docs/bia_and_recovery.md), [test and penetration report](docs/test_and_pentest_report.md), [development log](docs/dev_log.md), and [contribution and AI statement](docs/contribution_and_ai_statement.md). Review evidence gaps and add actual team, manual test, peer test, and recording details before submission.

## Project Context

- **Track:** B1. This individual IAS project adds authentication, access control, audit, encryption, tests, and security documentation to the existing CCCS 106 Flet learning app.
- **Submission:** Individual submission with instructor consent, as reported by the student. Attach the required consent and student identity evidence to the course submission.
- **Organization:** Fictional school learning group. Included records are intended to be synthetic.
- **Related SDGs:** SDG 4 (Quality Education) relates to language learning. SDG 16 (Peace, Justice, and Strong Institutions) relates to permission checks and audit records.

## Known Limitations

- The application does not encrypt the full SQLite database or its backups.
- This local prototype has no MFA, remote monitoring, or distributed IP based rate limiting.
- Login locking is per account.
- Classroom peer testing and the recorded demo are course tasks; consult the evidence documents for current completion status.
- Do not enter real student or personal information in this demo.
- `security/bandit_report.txt` and `security/pip_audit.txt` contain dated scan evidence. Re run the scans after code or dependency changes; see [`docs/test_and_pentest_report.md`](docs/test_and_pentest_report.md) for findings and dispositions.

## Sources and Acknowledgments

| Source | Use |
|---|---|
| [Python `sqlite3` documentation](https://docs.python.org/3/library/sqlite3.html) | SQLite connections, bound parameters, and backup API. |
| [OWASP Top 10:2021](https://top10.owasp.org/2021/) | Security risk categories used in the project mapping. |
| [PyJWT documentation](https://pyjwt.readthedocs.io/en/stable/) | Signed token handling and expiry verification. |
| [Cryptography Fernet documentation](https://cryptography.io/en/stable/fernet/) | Authenticated encryption for reviewer notes. |
| [National Privacy Commission, Data Privacy Act](https://privacy.gov.ph/data-privacy-act-/) | Educational mapping to RA 10173 principles and safeguards. |

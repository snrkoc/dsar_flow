# CLAUDE.md

Castrum DPO: a data protection toolbox for Swiss SMEs and NGOs under the Swiss FADP and, where it
applies, the EU GDPR. Python, Streamlit, SQLite. Learning prototype: synthetic data only, not legal advice.

## Architecture

The rule: **Streamlit screens contain no business logic.** Legal rules, storage, templates and exports
live in plain Python modules that never import Streamlit and can be tested without the UI. A screen
reads input, calls those modules and shows the result. Only `app.py`, `auth_ui.py`, `ui.py` and
`modules/*.py` may import Streamlit; `api/` never does.

### Web API (FastAPI, for the React app; replaces Streamlit page by page)

- `api/main.py`: `create_app()` and `app` (`uvicorn api.main:app`); error format, security
  headers; no `/docs` (CDN scripts), schema at `/api/openapi.json`
- `api/deps.py`: one SQLite connection per request, signed-in user from the `castrum_session`
  cookie, `org_access(need)` role check for reads and writes (404 for organisations the user
  cannot open)
- `api/errors.py`: `{"error": {"code", "message"}}`, core messages translated per request
- `api/cookies.py` + CSRF check in `api/main.py`: httpOnly SameSite=Strict session cookie;
  every POST/PUT/PATCH/DELETE needs the `X-CSRF-Token` header equal to the `castrum_csrf`
  cookie; between password and 2FA only a 10-minute pending token (`auth.start_pending`)
- `api/routes/auth.py`: sign-in, 2FA code and set-up, sign-out, forgot/reset, invitations
- `api/routes/`: one file per area; routes stay thin (no legal rules)
- Settings from the environment: `CASTRUM_DB`, `CASTRUM_SECURE_COOKIES`
- Tests: `test_api_*.py` (FastAPI TestClient under `unittest`)

### React app (`web/`, TypeScript; replaces the Streamlit screens page by page)

- Vite + React + Mantine (theme: option A navy/light in `web/src/theme.ts`, 5 status colours),
  TanStack Query, React Router (url paths as in Streamlit), Lingui (PO files)
- `src/api.ts` (fetch with CSRF header, `ApiError`), `src/shell/` (top bar, 5 sections with
  drop-down, organisation, EN | FR, user menu), `src/auth/` (sign-in screens),
  `src/components/` (StatusPill, CountCard, Box, PageHeader, AskDpoButton), `src/pages/`
- Texts: `i18n._("English text")` (plain calls, no macros); after changing texts:
  `cd web && npm run extract`, then `python -m tools.web_translations` (copies French from the
  Python catalogue), fill in the rest in `web/locale/fr/messages.po` (`test_web_i18n.py`)
- No CDN, fonts bundled (`@fontsource/inter`), strict Content-Security-Policy from the API
- Tests: `npm test` (Vitest), `npm run e2e` (Playwright, synthetic DB from `web/e2e/seed.py`)
- npm packages pinned exactly (`package.json` + `package-lock.json`)

### UI layer (Streamlit)

- `app.py`: entry point (`streamlit run app.py`), sign-in gate, top menu by role (sections from
  `menu.py`, each a drop-down list of its pages), page routing
- `auth_ui.py`: sign-in, 2FA code and set-up, forgotten password, reset and invitation links
- `ui.py`: small shared UI helpers (incl. `ui.dataframe` / `ui.data_editor`, which translate table columns)
- `ui_lang.py`: language of the browser session (`from ui_lang import _`, `ui_lang.tr`, `ui_lang.err`)
- `modules/`: one file per page
  - `home.py`, `dashboard.py`, `wizard.py` (setup wizard), `gap_analysis.py` (yearly gap analysis)
  - `requests.py` (data subject access requests), `report_request.py` (staff pass on a request)
  - `ropa.py` (record of processing activities), `processors.py` (processors and disclosure abroad)
  - `privacy_notices.py`, `consent_forms.py`, `dpia.py`, `security.py`, `incidents.py`
  - `account.py` (My account), `members.py` (members, roles, invitations), `platform.py` (tool owner)
  - `dpo_inbox.py` (human DPO team answers clients)
  - `documents.py` (Document library), `diagnostic.py` (planned, placeholder)

### Rules (fixed, no AI, no Streamlit)

- `deadlines.py`: response deadlines for access requests
- `registre_check.py`: is a record of processing activities required
- `processors.py`: processor and disclosure-abroad rules
- `notices.py`: privacy notice and cookie notice drafted from the record
- `consent_forms.py`: consent form rules and text built from the RoPA
- `dpia.py`: impact assessment rules
- `security.py`: technical and organisational measures rules
- `incidents.py`: breach choice lists, risk suggestion, notices due
- `wizard_rules.py`, `wizard_flow.py`, `wizard_apply.py`: setup wizard rules, questions/progress,
  applying confirmed results as drafts in the other modules
- `progress.py`, `dashboard.py`: onboarding checklist, urgent deadlines, next step
- `gap.py` + `gap_catalogue.py`: gap analysis rules (priority, score, action plan, yearly repeat) and
  its fixed themes, questions and automatic checks read from the other modules
- `sector_templates.py`: sector starter packs (Swiss association): pre-ticked activities, legal
  bases, consent forms and library drafts; `storage.template_items` keeps their review
- `menu.py`: the five top menu sections and their pages, filtered by role
- `identity.py`: match a request to the (synthetic) customer database
- `library.py`: document library: which internal documents are needed, statuses, review dates,
  upload checks

### Catalogues and fixed texts (templates)

- `registre_catalogue.py`, `dpia_catalogue.py`, `security_catalogue.py`, `tools_catalogue.py`
- `notice_texts.py`, `consent_texts.py`, `library_texts.py`, `letters.py` (fixed letter wording)
- `localities.py` + `data/swiss_localities.csv`: Swiss postcodes and cantons (offline)
- `data/*.csv`: synthetic CRM, billing, support, processing and lexicon data

### Storage, accounts and security

- `storage.py`: all SQLite access (cases, RoPA, notices, DPIA, incidents, ...); every change checks
  the role through its journal helpers and is rolled back if not allowed
- `auth.py`: accounts, Argon2id hashes, lockout, sessions, TOTP 2FA, recovery codes, reset/invite tokens
- `access.py`: roles per organisation, page visibility, support access, licence status
- `accounts.py`: account deletion lifecycle (pending, closed, purged) and leaving an organisation
- `audit.py`: central hash-chained audit log (account ids only, no names or e-mails)
- `platform_admin.py`: customer organisations, first Org Admin, licences
- `support.py`: human DPO support, message checks

### Languages (English and French)

- `i18n.py` (no Streamlit): gettext with an explicit language, `N_`, `pgettext`, `fmt` (LazyText),
  `Joined`, `translated`, `legal_ref` / `find_refs`, Swiss dates and numbers, French spacing
- `glossary.py`: fixed English-French glossary; `locale/fr/LC_MESSAGES/messages.po` (read with Babel, no .mo)
- Documents and e-mails use the organisation's document language (`storage.document_language`)

### Exports

- `report.py`: access report PDF (French only)
- `audit_report.py`: compliance report PDF (draft, approval, stored with SHA-256)
- `registre_export.py`: RoPA as Excel (CNIL layout) and PDF
- `dpia_export.py`, `consent_export.py`: Markdown / PDF (fpdf2)
- `gap_export.py`: report of an approved gap analysis as PDF (fpdf2) and Word (python-docx)
- `library_export.py`: Word drafts of the library templates (python-docx)

### Mail, intake and AI

- `intake.py`, `mailfetch.py`, `autocheck.py`: open cases from `inbox/` files and an IMAP test mailbox
- `mailer.py`: invitation and reset mails, written to `outbox/` (no provider yet)
- `alerts.py`, `reminders.py`: internal alert mail and open-case digest
- `ai.py`, `registre_ai.py`: local model (Ollama) suggestions only; `evaluate.py` measures them

### Tools (command line)

- `tools/create_admin.py`, `tools/migrate_users.py`, `tools/migrate_accounts.py`,
  `tools/purge_accounts.py` (daily job), `tools/update_localities.py`; `reset_demo.py` for a clean demo

## Coding

- PEP 8, type hints on functions, a docstring on every module and public function
- Code, comments and identifiers in English. UI texts are written in English as gettext msgids and
  translated into French in `messages.po`:
  - screens (`modules/*.py`): `_("English text")`; modules imported once (`ui.py`, backend) mark texts
    with `N_()` / `pgettext()` and translate them where they are shown
  - texts with values: one template with named placeholders (`i18n.fmt(N_("... {x} ..."), x=...)`),
    never pieces joined with `+`
  - never use a status code ("open", "done", "other") as a plain msgid; use `pgettext(context, text)`
  - never call `gettext.install` (one Streamlit process serves many users)
- After changing UI texts: `pybabel extract -F babel.cfg --no-location --sort-output -o locale/messages.pot .`,
  `pybabel update -i locale/messages.pot -d locale -l fr --no-fuzzy-matching --ignore-obsolete`,
  then fill in the French of the new empty entries (`test_i18n.py` fails otherwise)
- New logic goes into a non-Streamlit module with its own tests, never into `modules/` or `app.py`

## Tests

- `unittest` for the logic modules (`test_<module>.py`) and Streamlit `AppTest` for the screens
  (`test_app*.py`; `apptest_login.py` signs an AppTest in)
- Run the whole suite from the repo root:

  ```bash
  python3 -m unittest
  ```

  One file: `python3 -m unittest test_dpia -v`. PDF tests need `pypdf`.
- **The full suite must be green before any change is handed over.** Add or update tests with every change.

## Security

- Passwords: Argon2id only (argon2-cffi). Tokens stored only as SHA-256
- Role checks are enforced in the backend (`access.py` + `storage.py`), never only by hiding a button
- Every relevant action is written to the audit log (`audit.py`); never break the hash chain
- **Never commit:** databases (`*.db`), `.env`, `outbox/`, `inbox/`, `demo_backup/`, `docs/samples/`,
  or any real customer data. Use synthetic data only

## Legal

- Never write "nLPD". Use **FADP** (and OPDo for the ordinance, GDPR for the EU regulation);
  in French: LPD, OPDo, RGPD, PFPDT.
  The stored value `"nLPD"` in the `law` field of old cases is a legacy key; do not use it in new
  text, UI or code paths
- Cite in full: law + article + paragraph + letter, e.g. "FADP art. 25 para. 2 let. b",
  "GDPR art. 17 para. 1 let. a"; French as on Fedlex/EUR-Lex: "art. 25, al. 2, let. b, LPD",
  "art. 17, par. 1, point a), RGPD"
- Rules decide, AI only drafts, a named person approves. AI output is never a decision
- No data leaves Switzerland: no foreign cloud APIs or providers for customer data; AI runs locally

## Working style

- Answer the user in **Turkish**
- For large tasks, first write a short design and wait for approval
- Commit only with the user's approval
- Push and PR only when the user says so; the user merges

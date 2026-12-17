# Castrum DPO

A data protection toolbox for Swiss associations and NGOs, under the Swiss LPD (FADP) and, where it applies, the EU GDPR. Each duty is a module in the top menu. Two modules are built: Requests (formerly Accès and DSAR Flow) tracks data access requests end to end, and RoPA keeps the record of processing activities; the others are placeholders for now.

> Not legal advice and not production software. Use synthetic data only.

![Accès module: request list, reminders and the DPO decision step (synthetic data)](docs/screenshot.png)

## Structure

- `app.py`: entry point, top bar (brand and one link per module) and shared styling
- `ui.py`: shared helpers, including the organisation bar under the top bar: the organisation chosen there is used by every module, and a change of organisation clears the page fields. Cases made before organisations existed, the prototype inbox and the customer file belong to "Entreprise Fictive SA (demo)"
- `modules/requests.py`: Accès, data subject access requests (LPD art. 25 ff., GDPR art. 15)
- `modules/ropa.py`: RoPA, record of processing activities (FADP art. 12, OPDo art. 24): check whether a record is required, then one entry per activity (based on the CNIL basic template, adapted to Swiss law); logic in `registre_check.py`
- `modules/processors.py`: Processors and transfers, data processors (FADP art. 9) and disclosures abroad (art. 16 and 17); logic in `processors.py`
- `modules/privacy_notices.py`: Privacy notices, the privacy notice (FADP art. 19 to 21, GDPR art. 13 and 14) and the website cookie notice (LTC art. 45c), drafted with fixed templates from the organisation, the RoPA and the data processors; gaps are listed and marked in the draft; export as Markdown, HTML and PDF; a person approves numbered versions; logic in `notices.py`
- `modules/incidents.py`: Incidents, data security breaches (FADP art. 24, DPO art. 15, GDPR art. 33 and 34): register of every incident, risk suggested by fixed rules and confirmed by a named person, list of who must be told and by when (FDPIC with an internal 24 h target, one EU/EEA authority per country within 72 h unless there is a main EU establishment, the people affected, or the data controller when the organisation is a data processor), drafts from fixed templates, notices recorded by the person who sent them, closing read-only with a retention date of two years; CSV export of the register; staff report form (role Reporter sees only the form and their own reports; the DPO triages each report into a new incident, an existing one, or "not a personal data breach" with a reason; deadlines start when the reporter noticed it); optional internal e-mail alert to the organisation's contact, off unless `DSAR_ALERT_SMTP_*` is set (`alerts.py`, no incident details in the e-mail); an organisation cannot be deleted while incidents must be kept; logic in `incidents.py`
- `modules/wizard.py`: Setup wizard, plain yes/no and multiple-choice questions in 8 steps (about one hour), then a check-and-confirm step: fixed rules (`wizard_rules.py`, no AI) show each result with its reasons and full legal references (FADP and GDPR applicability, record duty under FADP art. 12 and OPDo art. 24 and GDPR art. 30 para. 5, EU representative, DPO, sensitive data, impact assessment, processors and disclosure abroad, privacy and cookie notices, children, Vaud LPrD art. 3 para. 2 let. e for public tasks); "I don't know" never blocks and becomes a question for the DPO, sent to the DPO chat only when the person clicks Send; a named person confirms, then `wizard_apply.py` creates drafts through the existing modules (RoPA activities from `registre_catalogue.py`, data processors from `tools_catalogue.py` with the provider's country and hosting country left to check, privacy and cookie notice settings); a second run adds only what is missing and never changes what exists. Answers are saved at every step (`wizard_sessions` table) so the person can stop and resume; questions and progress in `wizard_flow.py`
- `modules/dashboard.py`: Dashboard, one "Next step" card and the status of each area (organisation profile, RoPA, processors, privacy and cookie notices, requests, incidents, and coming modules), computed in `dashboard.py` from the other modules' data
- `modules/security.py`: Security, technical and organisational measures (FADP art. 8, OPDo art. 1 to 5, GDPR art. 32 where it applies), the single source of truth for security measures: 34 plain-language yes/no questions in 7 areas (catalogue `security_catalogue.py`, checked against the FDPIC TOM guide, course Module 6 and the Clusif incident guide), each with answer (Yes, Partly, No, Not relevant with a reason, Don't know), owner, evidence, review date (12 months by default) and optional scope to some RoPA activities; fixed rules in `security.py` (no AI) raise measures to essential for sensitive data or vulnerable people, mark logging and a processing regulation as required by law for sensitive data on a large scale or high-risk profiling (OPDo art. 4 and 5), compute G5 from Processors and a protection need per activity (OPDo art. 1 para. 2, a person may change it with a reason); tabs Overview (score ring, top 3 next steps, serious gaps, one coloured tile per area), Checklist (open first, pencil pop-ups, custom measures, CSV), Protection needs, Questions and answers. The old RoPA security tick boxes are imported once as "Partly, to confirm" and are read-only since; RoPA section 4 and its exports, the privacy notice (area names only), Incidents (encryption hint, breach readiness, "Review a security measure") and the dashboard read from Security
- `modules/dpia.py`: DPIA, data protection impact assessment (FADP art. 22 and 23, OPDo art. 14, GDPR art. 35 and 36 where it applies): a three-step check per RoPA activity or group of similar activities (factors that always mean a high risk, the ten notable factors of the FDPIC fact sheet of August 2023, an overall view), with answers suggested from RoPA, Processors and the setup wizard; fixed rules D1 to D6 (no AI) give Required, Recommended, Not needed or Ask your DPO, and a named person confirms and decides (a refused recommended DPIA needs a reason; the check is kept as evidence); a planned processing first becomes a draft RoPA activity; each DPIA has the eight sections of the fact sheet, prefilled from the organisation, RoPA and Processors, a fixed list of 12 risks preselected by rules, a 4 x 4 likelihood x severity matrix before and after the measures, measures linked live from Security (a new measure is added to Security as planned, with owner and due date), residual risk computed by rule, approval by a named person that locks the version, FDPIC consultation (2 months, +1; or the own adviser, art. 23 para. 4) and EU authority (8 weeks, +6) with dates, review due after 12 months or when a linked RoPA activity changes, no deletion until two years after the processing ends, Markdown export; logic in `dpia.py`, `dpia_catalogue.py`, `dpia_export.py`
- `modules/consent_forms.py`: Consent forms (FADP art. 6 para. 6 and 7, art. 19 para. 2 and 4; GDPR art. 7 to 9 where it applies): written consent forms built from the RoPA activities based on consent (consent set to Yes in the RoPA, or consent chosen as legal basis in the privacy notice); one form can cover several activities (for example a membership form with newsletter and photos); one empty box per purpose, a separate express box naming the sensitive data, a signature block for a parent and for a young person able to understand the form (Swiss Civil Code art. 16 and art. 19c para. 1; GDPR art. 8 noted for online services offered to children); fixed rules C1 to C8 (no AI) list what is missing and block approval while something must be fixed (missing data categories, withdrawal method, contact details, voluntary consent, disclosure abroad without safeguard); a pencil pop-up saves missing consent fields in the RoPA; approval by a named person keeps a numbered snapshot of the printed text; "Needs update" when the RoPA, a data processor or the organisation changes after approval; an approved form cannot be deleted, only set to no longer used; printable PDF (fpdf2) with a draft mark until approved; overview with ring, next steps, red strip for sensitive data without an approved form, coloured tiles; Dashboard area. No list of people who signed: the RoPA says where the signed forms are kept. Logic in `consent_forms.py`, texts in `consent_texts.py`, PDF and preview in `consent_export.py`
- Compliance report (Dashboard button "Compliance report (PDF)"): one audit-ready PDF for the board, an auditor, a donor or the FDPIC (GDPR art. 5 para. 2 and art. 24 para. 1; FADP art. 49 para. 3 and art. 50 para. 1 let. a): cover with summary (% in order, count tiles, urgent deadlines, top open items), organisation profile, RoPA, processors and transfers, privacy notices, security measures, DPIA, consent forms, requests and incidents in the period (numbers and references only, no names), activity log extract with a check of the SHA-256 hash chain, action plan, legal references and method; optional appendix with the full RoPA records. Default period: last 12 months. A draft is not stored; a named Org Admin or DPO / Editor approves it, then the PDF is stored with its SHA-256 fingerprint (`audit_reports` table, numbers CR-YYYY-NNN) and the approval goes to the audit log; viewers can download approved copies. Logic in `audit_report.py`; fonts: DejaVu Sans in `fonts/` (free licence, `fonts/DejaVu-LICENSE.txt`), so accents and signs such as œ, ’ and € print
- `documents.py`: planned module (placeholder page); `modules/diagnostic.py` is no longer in the menu (replaced by the Setup wizard). Menu order: Dashboard, Setup wizard, RoPA, Processors and transfers, Privacy notices, Requests (`modules/requests.py`), Incidents, Security, DPIA, Consent forms, Documents
- `ui.py`: helpers shared by the pages
- `registre_export.py`: Excel (CNIL layout, no extra dependency) and PDF export of the register
- `registre_catalogue.py`: fixed catalogue of typical processing activities (associations and companies); each entry becomes a prefilled draft fiche
- `registre_ai.py`: drafts a register from a short description (the local model only picks catalogue entries, keyword rules add their own suggestions and work without the model) and flags probable sensitive data (FADP art. 5 let. c) in fiche text with fixed keyword rules; a person decides
- `localities.py`, `data/swiss_localities.csv`: Swiss postcodes, towns and cantons for the address picker. Source: Federal Office of Topography swisstopo, official directory of towns and cities (free geodata, OGD). Refresh monthly with `python tools/update_localities.py`
- `test_app.py`: AppTest tests of every page and of the Registre flow

## What the Requests module does today

- Registers a request with its receipt date, the channel it came through (e-mail, phone, post, in person; any form is valid for the right of access) and the applicable law
- Reads new mail from an IMAP mailbox such as a Gmail test account (optional, see below) and opens cases automatically from it and from text files in `inbox/` (`python3 intake.py --demo`, or `--watch`); a person must confirm type and law
- Calculates the response due date (LPD: 30 days; GDPR: one month; both: the earlier date)
- Lists cases by urgency and flags due dates that fall on a weekend
- Records one deadline extension with its reason (GDPR: at most two further months)
- Enforces the order `new -> in_review -> approved -> sent -> closed`, so approval cannot be skipped. Each case shows where it stands in the 5-stage procedure (Enregistrer, Identifier, Traiter, Répondre, Clôturer); closing records how many days the answer took and whether the deadline was met, and the case list shows open, overdue and average figures
- Keeps an audit log of who changed what, and when
- Shows the request message inside the case, as plain text
- Verifies identity automatically only if name and email match the synthetic `customers.csv` and DMARC passed; otherwise a person records the check
- Blocks approval until identity is verified and the DPO has recorded a decision (full answer, partial answer, refusal or deferral; a legal ground from art. 26 LPD and a reason are mandatory except for a full answer). A full or partial answer also needs a confirmed pre-approval check: complete and correct, requester's own data only. The reply letter says the answer is free of charge
- The synthetic register of processing activities says where each system is hosted, who the processor is, how long data is kept and how it is secured; the report shows location, processor and safeguards for transfers abroad, never the security measures
- Records how the approved answer is delivered (encrypted file with the password sent through another channel, registered post, or encrypted USB key in person); the case cannot be marked as sent without it. The report ends with a lexicon explaining the field names and codes it contains
- While the page is open, the inbox is checked automatically once a day from 10:30 (a missed check is made up when the page is opened later) and a notice lists any new requests; set `DSAR_AUTO_INBOX=0` to switch this off
- A reminder list (overdue, due soon, waiting for confirmation or identity, delivery missing) on the page and as `python reminders.py`; fixed-wording draft letters in French (acknowledgement of receipt, identity request, extension notice, reply letter that follows the DPO decision and the delivery method) that you copy; the tool sends nothing
- Collects a verified customer's records from synthetic CRM, billing and support files into a PDF (marked as draft until approved); internal notes are shown to the DPO and stay out of the report unless the DPO answers fully and confirms they name no one else
- Suggests a request type with a local model (Ollama, `llama3.2:3b`); a person decides

## Run it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
ollama pull llama3.2:3b   # needs the Ollama app
streamlit run app.py
```

Then create the first account: `python -m tools.create_admin` (or `python -m tools.migrate_users` for an existing `dsar.db`, see "Sign-in, users and roles").

Tests: `python3 -m unittest -v` (the PDF tests need `pip install pypdf`)

### The new app (React + FastAPI, being built page by page)

The new interface replaces the Streamlit screens step by step; until a page is moved it
shows a note and the page still works in the Streamlit app (same database). It needs
Node.js (LTS, e.g. `brew install node`).

```bash
cd web && npm ci && npm run build && cd ..                      # once, and after changes
CASTRUM_SECURE_COOKIES=0 uvicorn api.main:app --port 8000      # http://localhost:8000
```

`CASTRUM_SECURE_COOKIES=0` only on your own computer over plain http; on a server the
cookies stay Secure (HTTPS). For working on the screens: run the API as above and
`cd web && npm run dev` (http://localhost:5173, forwards `/api` to port 8000).

Tests of the new app: `cd web && npm test` (components) and `npm run e2e` (browser, after
`npm run build`; uses its own synthetic database). The Python tests cover the API.

### Optional: connect a Gmail test mailbox

Use a new, dedicated mailbox and synthetic requests only.

1. In the Google account turn on 2-step verification, then create an app password (Google account, Security, App passwords).
2. Copy `.env.example` to `.env` and fill in the address and the app password. `.env` is ignored by git; never commit it.
3. Start the app. "Check inbox" and the daily automatic check now read unread mail, save each message as a file in `inbox/`, mark it as read and open cases as before. The tool never sends, deletes or moves mail.

The DMARC result is taken from the first `Authentication-Results` header only if it names the trusted server (`mx.google.com` by default). A forged header added by the sender is ignored. Attachments are not read.

## Classifier results (small synthetic sets, English and French)

| Prompt | Set | Correct |
| --- | --- | --- |
| First version | development (20) | 15 |
| Improved | development (20) | 17 |
| Improved | holdout (14) | 13 |

The improved prompt still labelled some real access requests as `other`. These sets are too small to claim a general accuracy.

Run: `python3 evaluate.py` and `python3 evaluate.py holdout_requests.csv`

## Known limitations

- The automatic daily inbox check runs only while the Accès page is open

- Weekend due dates are flagged but not moved; public holidays are not handled
- The extension notice itself is not generated or sent by the tool
- No login or roles: the actor name is typed in and not verified
- The audit log is not tamper-proof
- Message text is stored unencrypted in the local database, with no retention or deletion rule yet
- For files dropped into `inbox/` the mail check is simulated by a `Mail-Check` line; with a connected mailbox it comes from the trusted server's `Authentication-Results` header, never from the message text
- An app password gives full access to the mailbox: use a dedicated test account
- A registered mailbox can itself be compromised; replies should go only to the registered address
- The model can miss real requests, so an "other" suggestion must still be read by a person
- Due dates follow the access-request rules for every type, which is a simplification

## Scope

Only the right of access is handled end to end. Erasure, rectification and "other" requests can be registered but have no workflow of their own; data portability (art. 28 LPD) and the other neighbouring rights are not built. Special cases from the course (video surveillance, blacklist enquiries, police requests that need a prosecutor's order) are out of scope. The tool does not separate a person's employee and customer capacities: the synthetic data has no HR source, so the DPO must keep HR data out of a customer answer.

## Planned

- Optional wording help from a local model for free-text parts of letters (the legal parts stay fixed), with human approval
- Masking of personal data before any model call
- Check of the report wording and content against LPD Art. 25 and GDPR Art. 15

## Sign-in, users and roles

Nothing is shown before sign-in. Design (approved 13 December 2026): https://claude.ai/artifact/DT59ByE9yAodZ6N2SstHsk

- `auth.py` (no Streamlit): accounts, Argon2id password hashes (argon2-cffi; a random salt per hash), at least 12 characters and no common password, 5 failed attempts lock the account for 15 minutes, same message for an unknown e-mail and a wrong password; sessions end after 30 minutes without activity and after 12 hours; two-step verification with an authenticator app (TOTP, pyotp) and 10 single-use recovery codes, required for the platform administrator and Castrum DPO staff, optional for others unless the organisation requires it; password reset link (60 minutes) and invitation link (7 days), single use, only the SHA-256 of the token is stored
- `access.py` (no Streamlit): roles per organisation (Org Admin, DPO / Editor, Reporter, Viewer), which pages each role sees, support access granted by the Org Admin (read only or edit, 1 hour, 24 hours or 7 days, with a reason, can be ended), licence status per organisation (trial, active, suspended = read only, closed = no access), "require 2FA" per organisation. `storage.py` checks the right inside every change (through its journal helpers), so a screen cannot change data the role does not allow; the change is rolled back otherwise. A database without any account (before migration, and the old tests) stays open as before
- `audit.py` (no Streamlit): one central activity log in a separate file (`dsar_audit.db`), append-only, each entry chained to the previous one by a SHA-256 hash (`verify_chain`); sign-ins, failures, lockouts, invitations, role changes, support access, licences, every change made through storage, and downloads (`ui.log_export`). Applies OPDo art. 4 para. 4 and 5 by choice
- `platform_admin.py` (no Streamlit): the platform administrator creates a customer organisation with no member, sets its licence and invites its first Org Admin, creates Castrum DPO accounts and links them to a customer as DPO / Editor; sees names, licence and counts, never customer content (FADP art. 9 para. 1 let. a)
- `mailer.py`: invitation and reset e-mails. No e-mail provider yet: mails are written to `outbox/` and the screen shows the link (test mode). The provider must be Swiss (open decision)
- Screens: `auth_ui.py` (sign in, 2FA code, first 2FA set-up, forgotten password, reset and invitation links via `?reset=` and `?invite=`), `modules/members.py` (people, invitations, roles, closing access, 2FA rule, support access, activity log), `modules/account.py` (name, password, 2FA, my organisations, delete my account), `modules/platform.py` (platform administrator), `modules/report_request.py` (a Reporter passes on a request received from a person; it lands in Requests as "to confirm")
- Reporter: sees only "Report an incident" and "Pass on a request", with the status of their own submissions. Viewer: reads every module including requests and incidents, changes nothing, no setup wizard, no DPO chat
- First start: `python -m tools.create_admin` (asks e-mail, name and password; 2FA is set up at the first sign-in). Existing data from before sign-in: `python -m tools.migrate_users` copies `dsar.db` to `demo_backup/<date-time>/`, then asks an e-mail for each old user name ("demo", "dpo", ...); the account keeps the old name as id, so memberships and journals stay linked; "demo" chooses a password and can be made the platform administrator; the others get a link to choose theirs. "Switch user" no longer exists
- Limits: reading is controlled by the menu and the page checks, writing by the backend; edit buttons are still shown to viewers (a change is refused with a message). A browser reload asks to sign in again (persistent sign-in with a secure cookie comes with the cloud step). Per-organisation mailboxes and customer files are not built yet
- Tests: `test_auth.py`, `test_access.py`, `test_app_auth.py`; `apptest_login.py` signs AppTests in

## Account deletion and leaving an organisation

Design (approved 13 December 2026): https://claude.ai/artifact/UCdTBWAwb8RxbUUVajBq7Z

- Accounts have an opaque id (`a_` and 16 hex characters), never the e-mail. Histories, journals and the audit log store this id; screens show the name (`accounts.who`, `accounts.humanize`)
- `accounts.py` (no Streamlit): an account is deleted by the person (My account, password and 2FA code) or by the platform administrator; an Org Admin only closes a member's access to their own organisation. Lifecycle: deletion pending for 30 days (no sign-in, sessions and links ended, memberships closed, the platform administrator can cancel) -> closed (password hash, 2FA, recovery codes, sessions and links deleted, e-mail freed; only the name stays) -> purged 2 years later (identity deleted; screens show "Former user #XXXX"). The last Org Admin of an organisation with other members and the last platform administrator cannot be deleted
- Why 2 years: proof of who approved or changed what and security investigations (FADP art. 6 para. 2 and 3, art. 31 para. 1); at least the one-year log period of OPDo art. 4 para. 5; shorter than CO art. 60 para. 1 for proportionality; then destroyed (FADP art. 6 para. 4). Right to deletion: FADP art. 32 para. 2 let. c; GDPR art. 17 para. 1 let. a and para. 3 let. e
- Approvals (notices, DPIA, register check, incident risk, setup wizard, consent forms) store a signature "Name (Role)" at the time of approval; it belongs to the organisation's record and stays after the account is purged
- Audit log: no names or e-mails, only account ids, so a purge never touches a hashed line and `verify_chain` stays intact
- Daily job: `python -m tools.purge_accounts [--dry-run]` closes and purges what is due and logs one line per run (launchd on the Mac, a scheduler in the cloud)
- One-time step for existing databases: `python -m tools.migrate_accounts` (app stopped) backs up to `demo_backup/`, gives every account an opaque id in every table, turns old approvals into names, rewrites the audit log without e-mails, recomputes the hash chain and logs the old head hash; the old audit file is kept one year (`dsar_audit_before_reseal_<date>.db`), then the daily job removes it. Everybody signs in again afterwards
- Leaving: My account, "My organisations", Leave. Closing someone's access (Members) records when, by whom and why
- Tests: `test_accounts.py`, plus account screens in `test_app_auth.py`

## Languages (English and French)

Design (approved 17 December 2026): https://claude.ai/artifact/TLCpucEYch6rZ8J1cEt4V2

- Screens: English is the source language and the fallback. French texts live in `locale/fr/LC_MESSAGES/messages.po` (gettext, read with Babel at start-up; no compile step). Screens write `from ui_lang import _` and `_("English text")`; labels defined in backend modules are marked `N_("...")` and translated where they are shown. Placeholders are named (`{name}`)
- `i18n.py` (no Streamlit): languages, `gettext` / `ngettext` with an explicit language, `legal_ref` (English "FADP art. 19 para. 1 let. a", French "art. 19, al. 1, let. a, LPD", "art. 6, par. 1, point a), RGPD"; never "nLPD"), Swiss dates (17.12.2026, long "17 décembre 2026") and numbers, French spacing before : ; ? !
- `ui_lang.py`: the language of this browser session. Before sign-in it comes from the browser or the EN / FR switch on the sign-in box; after sign-in from the account (`users.language`). The EN / FR switch in the top bar and My account, tab Language, saves it on the account. Never `gettext.install`: one Streamlit process serves many users
- Documents have their own language: the organisation's "Language of documents" (`organisations.document_language`; empty means French for VD, GE, NE, JU, FR and VS, else English; `storage.document_language`) is the default, each document can differ
- `glossary.py`: the fixed English-French glossary (approved 17 December 2026). French names chosen by Koc: Registre; Sous-traitants et communication à l'étranger; Politique de confidentialité (also the title of the French notice); Droit d'accès; AIPD
- Legal references stay readable in the English texts; `i18n.find_refs` reads them back in both styles, and the tests check that every French text (screen catalogue and `notice_texts.py`) keeps the same articles, paragraphs, letters and laws, uses the French style with commas (as Fedlex: "art. 26, al. 1, let. a, LPD") and the glossary terms. Screen files must use English law names (FADP, GDPR, FDPIC); the stored request key "nLPD" is an old internal code and is never shown
- What is French so far (step 3): every screen of the app (menus, tabs, buttons, fields, badges, messages, help texts) and the labels of the backend modules (about 1,600 texts). Choice lists show their stored value through `format_func=_` or `ui_lang.labels(mapping)`. Page files (`modules/*.py`) run again on each rerun, so their own constants may use `_()` directly; modules imported once (`ui.py`, backend) use `N_()` and translate where the text is shown. Texts with values use one template with named placeholders, never pieces joined with `+`
- Step 4: the catalogues and rule texts are French too (RoPA activity catalogue, security measures, DPIA questions, wizard questions and results, tools, questions and answers). Catalogue entries keep English msgids marked `N_()`; screens show them with `ui_lang.tr(value)` (`i18n.translated(value, lang)`: deep-translates strings, tuples, lists, dict values and dataclasses; keys and codes stay unchanged; never save the result). Texts with values built in backend modules use `i18n.fmt(N_("... {x} ..."), x=...)` (a `LazyText` translated when shown) and `i18n.Joined(sep, parts)` for lists
- Records created from catalogues (wizard drafts, RoPA catalogue drafts, the example activity, the processor note) are written in the organisation's document language (`storage.document_language`); records already saved stay as they are
- Step 5: documents, PDFs and e-mails follow the language of the organisation's documents: RoPA export (PDF, Excel), compliance report (PDF), DPIA export, consent forms, incident notice drafts, e-mail alerts, invitations and password resets (the recipient's account language for sign-in e-mails). New privacy and cookie notices start in the document language; the notice keeps its own language setting. Backend functions take `lang` and translate eagerly (`i18n.gettext(text, lang)`); `Report` and the PDF classes keep their `lang`
- Step 5 also made the rule texts, error messages and table columns French: backend errors are raised with marked English messages and shown with `ui_lang.err(error)`; tables go through `ui.dataframe` / `ui.data_editor`, which translate the column names and (read-only tables) the cell texts at display time, so the data keeps its English values for styling and comparisons
- Words with two meanings use a context: `i18n.pgettext("status", "Open")` ("Ouvert") versus the button "Open" ("Ouvrir"). Status codes compared by the screens ("open", "done", "other") must never be plain msgids, because `ui_lang.tr` would translate them; a test checks this
- Still English or open: the DSAR letters and the access report (`letters.py`, `report.py`) are French-only as before; activity log entries already stored stay in their language; consent forms have no per-form language choice yet (they use the document language); the French legal templates (notices, consent forms, incident notices) must be proofread by a professional before the pilot
- After changing screen texts, update the catalogue, then translate the new empty entries:

  ```bash
  pybabel extract -F babel.cfg --no-location --sort-output -o locale/messages.pot .
  pybabel update -i locale/messages.pot -d locale -l fr --no-fuzzy-matching --ignore-obsolete
  ```
- Tests: `test_i18n.py` fails when a marked text has no French, a placeholder differs, "nLPD" appears, an English law name (FADP, GDPR, FDPIC) is in a French text or a French one in a screen file, a French text drops or changes a legal reference or a glossary term, or the EN / FR switch leaks between sessions

## How it was built

Built with the help of an AI assistant (Claude) as a learning project.

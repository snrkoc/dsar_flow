# DSAR Flow

A learning prototype that tracks data access requests under the Swiss nLPD (FADP) and the EU GDPR.

> Not legal advice and not production software. Use synthetic data only.

## What it does today

- Registers a request with its receipt date and applicable law
- Opens cases automatically from text files in `inbox/` (`python3 intake.py --demo`, or `--watch`); a person must confirm type and law
- Calculates the response due date (nLPD: 30 days; GDPR: one month; both: the earlier date)
- Lists cases by urgency and flags due dates that fall on a weekend
- Records one deadline extension with its reason (GDPR: at most two further months)
- Enforces the order `new -> in_review -> approved -> sent`, so approval cannot be skipped
- Keeps an audit log of who changed what, and when
- Shows the request message inside the case, as plain text
- Verifies identity automatically only if name and email match the synthetic `customers.csv` and DMARC passed; otherwise a person records the check
- Blocks approval until identity is verified
- Collects a verified customer's records from synthetic CRM, billing and support files into a PDF (marked as draft until approved); internal notes are held back for review
- Suggests a request type with a local model (Ollama, `llama3.2:3b`); a person decides

## Run it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
ollama pull llama3.2:3b   # needs the Ollama app
streamlit run app.py
```

Tests: `python3 -m unittest -v`

## Classifier results (small synthetic sets, English and French)

| Prompt | Set | Correct |
| --- | --- | --- |
| First version | development (20) | 15 |
| Improved | development (20) | 17 |
| Improved | holdout (14) | 13 |

The improved prompt still labelled some real access requests as `other`. These sets are too small to claim a general accuracy.

Run: `python3 evaluate.py` and `python3 evaluate.py holdout_requests.csv`

## Known limitations

- Weekend due dates are flagged but not moved; public holidays are not handled
- The extension notice itself is not generated or sent by the tool
- No login or roles: the actor name is typed in and not verified
- The audit log is not tamper-proof
- Message text is stored unencrypted in the local database, with no retention or deletion rule yet
- The mail check is simulated by a `Mail-Check` line in the text file; a real system must take it from the mail server, never from the message
- A registered mailbox can itself be compromised; replies should go only to the registered address
- The model can miss real requests, so an "other" suggestion must still be read by a person
- Due dates follow the access-request rules for every type, which is a simplification

## Planned

- Reply drafting with a local model, with human approval
- Masking of personal data before any model call
- Drafting of extension notices
- Check of the report wording and content against nLPD Art. 25 and GDPR Art. 15

## How it was built

Built with the help of an AI assistant (Claude) as a learning project.

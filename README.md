# DSAR Flow

A learning prototype that tracks data access requests under the Swiss nLPD (FADP) and the EU GDPR.

> Not legal advice and not production software. Use synthetic data only.

## What it does today

- Registers a request with its receipt date and applicable law
- Calculates the response due date (nLPD: 30 days; GDPR: one month; both: the earlier date)
- Lists cases by urgency
- Enforces the order `new -> in_review -> approved -> sent`, so approval cannot be skipped
- Keeps an audit log of who changed what, and when

## Run it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Tests: `python3 -m unittest -v`

## Known limitations

- Weekends, public holidays and deadline extensions are not handled
- No login or roles: the actor name is typed in and not verified
- The audit log is not tamper-proof
- Identity verification of the requester is not covered
- No AI features yet

## Planned

- Request classification and reply drafting with a local model, with human approval
- Masking of personal data before any model call
- Identity check step and deadline extension notices

## How it was built

Built with the help of an AI assistant (Claude) as a learning project.

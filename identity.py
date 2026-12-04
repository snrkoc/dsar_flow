"""Match a request to the synthetic customer database. Learning prototype."""
import csv
from pathlib import Path

CUSTOMERS = Path(__file__).parent / "customers.csv"


def load_customers(path: Path = CUSTOMERS) -> list:
    with open(path, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def check(name: str, email: str, mail_check: str, customers: list):
    """Return (verified, explanation). Anything doubtful goes to a person.

    mail_check stands for the result reported by the receiving mail server.
    A sender address alone can be forged, so it is never enough.
    """
    email = email.strip().lower()
    if not email:
        return False, "no email address"
    matches = [c for c in customers if c["email"].strip().lower() == email]
    if len(matches) != 1:
        return False, "email address not found once in the customer database"
    if matches[0]["name"].strip().casefold() != name.strip().casefold():
        return False, "name does not match the customer record"
    if mail_check.strip().lower() != "dmarc=pass":
        return False, "sender address not authenticated (no DMARC pass)"
    return True, f"registered email with DMARC pass, customer {matches[0]['customer_id']}"

"""Response deadlines for data access requests (learning prototype, not legal advice)."""
import calendar
from datetime import date, timedelta


def add_months(start: date, months: int) -> date:
    """Same day number `months` later; use the month's last day if it does not exist."""
    index = start.month - 1 + months
    year, month = start.year + index // 12, index % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def due_date(received: date, law: str) -> date:
    """law: 'nLPD', 'GDPR' or 'both'. Weekends and public holidays are not handled yet."""
    nlpd = received + timedelta(days=30)  # Art. 25(7) nLPD, Art. 18(1) OPDo
    gdpr = add_months(received, 1)        # Art. 12(3) GDPR
    if law == "nLPD":
        return nlpd
    if law == "GDPR":
        return gdpr
    if law == "both":
        return min(nlpd, gdpr)            # design choice: the earlier date
    raise ValueError(f"Unknown law: {law}")


if __name__ == "__main__":
    received = date.fromisoformat(input("Request received on (YYYY-MM-DD): ").strip())
    for law in ("nLPD", "GDPR", "both"):
        print(f"{law:5} -> {due_date(received, law)}")

"""Response deadlines for data access requests (learning prototype, not legal advice)."""
import i18n
from i18n import N_
import calendar
from datetime import date, timedelta


def add_months(start: date, months: int) -> date:
    """Same day number `months` later; use the month's last day if it does not exist."""
    index = start.month - 1 + months
    year, month = start.year + index // 12, index % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def due_date(received: date, law: str) -> date:
    """law: 'LPD', 'GDPR' or 'both'. Weekends and public holidays are not handled yet."""
    nlpd = received + timedelta(days=30)  # Art. 25(7) LPD, Art. 18(1) OPDo
    gdpr = add_months(received, 1)        # Art. 12(3) GDPR
    if law == "nLPD":
        return nlpd
    if law == "GDPR":
        return gdpr
    if law == "both":
        return min(nlpd, gdpr)            # design choice: the earlier date
    raise ValueError(i18n.fmt(N_('Unknown law: {law}'), law=law))


def is_weekend(day: date) -> bool:
    return day.weekday() >= 5  # Saturday or Sunday


def latest_extension(received: date, law: str):
    """Latest date an extension may set, or None if no fixed maximum is coded.

    GDPR Art. 12(3): up to two further months. LPD (Art. 18(2) OPDo): the new
    timeframe must be announced, with no fixed maximum in that article.
    """
    return add_months(received, 3) if law in ("GDPR", "both") else None


if __name__ == "__main__":
    received = date.fromisoformat(input("Request received on (YYYY-MM-DD): ").strip())
    for law in ("nLPD", "GDPR", "both"):
        print(f"{law:5} -> {due_date(received, law)}")

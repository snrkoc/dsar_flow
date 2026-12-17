"""Human DPO support: contact details, message checks and the privacy hints.

Pure logic, no Streamlit and no database: the "Ask your DPO" pop-up (ui.py), the DPO inbox page
(modules/dpo_inbox.py) and the storage layer (storage.py) use it.

Messages written in the tool stay in our own database (hosted in Switzerland), linked to the
organisation and the user. No outside messenger is used, so no customer data leaves Switzerland.
E-mail and phone are offered as plain links: the tool sends nothing by itself.
"""
import i18n
import re
from urllib.parse import quote
from i18n import N_

# --- Contact details of the human DPO team: change them here, and only here. ---
SUPPORT_EMAIL = "info@alpinelegalcyber.ch"
SUPPORT_PHONE = "00410000000"  # placeholder until the real number is known
EMAIL_SUBJECT = N_("Question for my DPO (Castrum DPO)")

# Users who answered as the DPO team before accounts existed. Now Castrum DPO accounts have
# the castrum_dpo flag (auth.py); this list is used only by an old database without accounts
# and by tools/migrate_users.py.
DPO_STAFF = {"dpo"}

MAX_LENGTH = 4000  # characters in one message

PRIVACY_NOTE = N_("Please do not share more personal data than needed. Describe the situation "
                "without names, dates of birth, AVS numbers, health details or bank details. "
                "If the DPO needs them, they will ask.")
STORAGE_NOTE = N_("Messages are stored in Castrum DPO, hosted in Switzerland, and only your "
                "organisation and the DPO team can read them.")

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")  # keeps tab and line breaks

# Personal data that a question rarely needs. A hint only: the person decides.
_HINTS = [
    ("an AVS number", re.compile(r"\b756[.\s]?\d{4}[.\s]?\d{4}[.\s]?\d{2}\b")),
    (N_("a bank account number (IBAN)"), re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}"
                                                 r"(?:\s?[A-Z0-9]{1,4})?\b")),
    (N_("a payment card number"), re.compile(r"\b(?:\d[ -]?){13,19}\b")),
    (N_("a date of birth"), re.compile(r"\b(?:born|birth|né|née|naissance)\b", re.IGNORECASE)),
    (N_("an e-mail address"), re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
]


def is_dpo_staff(user: str) -> bool:
    """True for a user who answers messages as the DPO team."""
    return (user or "").strip().lower() in DPO_STAFF


def clean_message(text: str) -> str:
    """The message as it will be stored; raises ValueError if it cannot be sent."""
    text = _CONTROL.sub("", (text or "").replace("\r\n", "\n")).strip()
    if not text:
        raise ValueError(N_("Write your message first"))
    if len(text) > MAX_LENGTH:
        raise ValueError(i18n.fmt(N_('The message is too long ({text} characters, at most {max_length}). Split it in two, or send it by e-mail'), text=len(text), max_length=MAX_LENGTH))
    return text


def personal_data_hints(text: str) -> list:
    """Kinds of personal data the message seems to contain, in plain words."""
    found = []
    for label, pattern in _HINTS:
        if pattern.search(text or "") and not (label == "an e-mail address"
                                               and _only_support_address(text)):
            found.append(label)
    if "an AVS number" in found and "a payment card number" in found:
        found.remove("a payment card number")  # an AVS number also looks like a card number
    return found


def _only_support_address(text: str) -> bool:
    addresses = set(re.findall(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", text or ""))
    return addresses <= {SUPPORT_EMAIL}


def mailto_link() -> str:
    """Opens the user's own mail program with the DPO address and a subject. No personal data
    goes into the link."""
    return f"mailto:{SUPPORT_EMAIL}?subject={quote(EMAIL_SUBJECT)}"


def tel_link() -> str:
    """tel: link for phones and computers that can call."""
    digits = re.sub(r"[^\d+]", "", SUPPORT_PHONE)
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    return f"tel:{digits}"


def phone_display() -> str:
    return SUPPORT_PHONE


def sender_label(message, viewer_is_dpo: bool) -> str:
    """Who wrote a message, from the point of view of the reader."""
    if message["from_dpo"]:
        return "You (DPO)" if viewer_is_dpo else f"DPO ({message['author']})"
    return message["author"]

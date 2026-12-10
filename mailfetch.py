"""Fetch new mail from an IMAP mailbox (for example a Gmail test account) into inbox/.

Each message becomes one text file in the format intake.py already reads, so the rest of the
tool does not change. Settings come from environment variables or a `.env` file (never commit it):

    DSAR_IMAP_USER=dsar.demo@gmail.com
    DSAR_IMAP_PASSWORD=<app password>        # Gmail: 2-step verification, then an app password
    DSAR_IMAP_HOST=imap.gmail.com            # optional
    DSAR_TRUSTED_AUTHSERV=mx.google.com      # optional: whose DMARC result is believed

Use a dedicated test mailbox with synthetic requests only. The tool reads mail and marks it as
read; it never sends, deletes or moves anything.
"""
import email
import hashlib
import imaplib
import os
import re
from datetime import date
from email import policy
from email.utils import getaddresses, parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

import intake

HERE = Path(__file__).parent
MAX_TEXT = 20000     # characters kept from one message
MAX_PER_RUN = 50     # messages fetched in one check


def settings(env=None, dotenv: Path = HERE / ".env"):
    """The mailbox settings, or None when no mailbox is configured."""
    values = {}
    if dotenv.exists():
        for line in dotenv.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not line.lstrip().startswith("#"):
                values[key.strip()] = value.strip().strip('"').strip("'")
    values.update({k: v for k, v in (os.environ if env is None else env).items()
                   if k.startswith("DSAR_")})
    if not values.get("DSAR_IMAP_USER") or not values.get("DSAR_IMAP_PASSWORD"):
        return None
    return {"host": values.get("DSAR_IMAP_HOST", "imap.gmail.com"),
            "user": values["DSAR_IMAP_USER"], "password": values["DSAR_IMAP_PASSWORD"],
            "trusted": values.get("DSAR_TRUSTED_AUTHSERV", "mx.google.com").lower()}


def mail_check(message, trusted: str) -> str:
    """DMARC result, read only from the first Authentication-Results header.

    The receiving server adds its own header on top. A sender can add forged ones further
    down, so a header counts only if the first one names the trusted server.
    """
    headers = message.get_all("Authentication-Results") or []
    if not headers:
        return "dmarc=none"
    first = " ".join(str(headers[0]).split())
    server = first.split(";", 1)[0].strip().lower()
    if server != trusted:
        return "dmarc=none"
    found = re.search(r"\bdmarc=(\w+)", first, re.IGNORECASE)
    return f"dmarc={found.group(1).lower()}" if found else "dmarc=none"


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        if tag in ("br", "p", "div", "li", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def _body(message) -> str:
    plain = message.get_body(preferencelist=("plain",))
    if plain is not None:
        text = plain.get_content()
    else:
        html = message.get_body(preferencelist=("html",))
        if html is None:
            return ""
        parser = _Text()
        parser.feed(html.get_content())
        text = "".join(parser.parts)
    return re.sub(r"\n{3,}", "\n\n", text.replace("\r\n", "\n")).strip()


def _line(value: str) -> str:
    """One line only: a value must never be able to add a header or end the header block."""
    return " ".join(str(value).split())


def to_text(message, trusted: str = "mx.google.com", today: date = None):
    """(file name, file content) in the format intake.py reads, or None if there is no text."""
    today = today or date.today()
    try:
        return _to_text(message, trusted, today)
    except ValueError:  # for example an address with a line break in it: refuse the message
        return None


def _to_text(message, trusted, today):
    name, address = (getaddresses([str(message.get("From", ""))]) or [("", "")])[0]
    name = _line(name) or _line(address.split("@")[0])
    body = _body(message)
    if not address or not body:
        return None
    try:
        day = parsedate_to_datetime(str(message.get("Date"))).date()
    except (TypeError, ValueError):
        day = today
    day = min(day, today)
    attachments = [p for p in message.iter_attachments()]
    subject = _line(message.get("Subject", ""))
    text = (f"Subject: {subject}\n\n" if subject else "") + body[:MAX_TEXT]
    if attachments:
        text += f"\n\n[{len(attachments)} attachment(s) not read by this tool]"
    key = hashlib.sha1(str(message.get("Message-ID", text)).encode()).hexdigest()[:12]
    content = (f"From: {name}\nEmail: {_line(address).lower()}\n"
               f"Mail-Check: {mail_check(message, trusted)}\nDate: {day.isoformat()}\n\n{text}\n")
    return f"mail-{key}.txt", content


def _already_saved(inbox: Path, name: str) -> bool:
    return any(inbox.glob(name)) or any((inbox / "processed").glob(f"*{name}")) \
        or any((inbox / "failed").glob(f"*{name}"))


def fetch_new(inbox: Path = intake.INBOX, config: dict = None, connect=None) -> list:
    """Save unread messages as files in inbox/ and mark them read. Returns report lines.

    Only problems are reported here; the cases opened from the files are reported by intake.
    """
    config = config or settings()
    if config is None:
        return []
    connect = connect or (lambda: imaplib.IMAP4_SSL(config["host"]))
    inbox.mkdir(exist_ok=True)
    try:
        server = connect()
        try:
            server.login(config["user"], config["password"])
            server.select("INBOX")
            _, found = server.search(None, "UNSEEN")
            report = []
            for number in found[0].split()[:MAX_PER_RUN]:
                _, data = server.fetch(number, "(BODY.PEEK[])")
                raw = next(part[1] for part in data if isinstance(part, tuple))
                message = email.message_from_bytes(raw, policy=policy.default)
                made = to_text(message, config["trusted"])
                if made is None:
                    report.append("Mail server: a message without readable text or sender "
                                  "was skipped")
                else:
                    name, content = made
                    if not _already_saved(inbox, name):
                        (inbox / name).write_text(content, encoding="utf-8")
                server.store(number, "+FLAGS", "\\Seen")
            return report
        finally:
            try:
                server.logout()
            except Exception:
                pass
    except Exception as problem:  # wrong password, no network: say so, never print the password
        return [f"Mail server: could not read the mailbox ({type(problem).__name__})"]


def collect_and_process(db, inbox: Path = intake.INBOX, **kwargs) -> list:
    """Fetch new mail (if a mailbox is configured), then open cases from everything in inbox/."""
    problems = fetch_new(inbox)
    return problems + intake.process_inbox(db, inbox, **kwargs)

"""E-mails sent by the tool itself: invitations and password reset links.

Pure logic, no Streamlit. Until a Swiss e-mail provider is chosen, nothing leaves the
computer: each mail is written as a .eml file in the folder outbox/ and the screen shows the
link, so the prototype can be tested. Mails are only created by a person's click (invite,
"Forgot password"), never automatically.

Data residency: the provider chosen later must send from Switzerland (open decision).
"""
import os
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import quote

import i18n
from i18n import N_

OUTBOX = Path(os.environ.get("CASTRUM_OUTBOX", "outbox"))
SENDER = "Castrum DPO <no-reply@castrum-dpo.ch>"  # placeholder until the provider exists


def base_url() -> str:
    return os.environ.get("CASTRUM_BASE_URL", "http://localhost:8501").rstrip("/")


def link(kind: str, token: str) -> str:
    """kind: 'invite' or 'reset'. The token is the only secret in the link."""
    return f"{base_url()}/?{kind}={quote(token)}"


def _write(to: str, subject: str, body: str) -> Path:
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = SENDER, to, subject
    message["Date"] = datetime.now().astimezone().strftime("%a, %d %b %Y %H:%M:%S %z")
    message.set_content(body)
    OUTBOX.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    path = OUTBOX / f"{stamp}-{to.replace('@', '_at_')}.eml"
    path.write_bytes(bytes(message))
    return path


def invitation_mail(to: str, org_name: str, role_label: str, inviter: str, token: str,
                    days: int, lang: str = i18n.DEFAULT) -> str:
    """Writes the invitation e-mail in the language lang; returns the link."""
    t = lambda text: i18n.gettext(text, lang)  # noqa: E731
    url = link("invite", token)
    _write(to, t(N_("Invitation to {org} on Castrum DPO")).format(org=org_name),
           t(N_("Hello,\n\n{inviter} invites you to work on the data protection of {org} in "
                "Castrum DPO, as {role}.\n\nOpen this link to accept and choose your password "
                "(valid {days} days, one use only):\n{url}\n\nIf you did not expect this "
                "invitation, ignore this e-mail.\n\nCastrum DPO")).format(
               inviter=inviter, org=org_name, role=t(role_label), days=days, url=url))
    return url


def reset_mail(to: str, token: str, minutes: int, lang: str = i18n.DEFAULT) -> str:
    """Writes the password reset e-mail in the language lang; returns the link."""
    t = lambda text: i18n.gettext(text, lang)  # noqa: E731
    url = link("reset", token)
    _write(to, t(N_("Reset your Castrum DPO password")),
           t(N_("Hello,\n\nSomeone asked to reset the password of this Castrum DPO account. "
                "Open this link to choose a new password (valid {minutes} minutes, one use "
                "only):\n{url}\n\nIf it was not you, ignore this e-mail: your password stays "
                "the same.\n\nCastrum DPO")).format(minutes=minutes, url=url))
    return url

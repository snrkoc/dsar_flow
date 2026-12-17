"""Internal e-mail alert to the organisation's data protection contact when staff report an
incident. Off by default: it is sent only when an SMTP server is configured in the environment
(DSAR_ALERT_SMTP_HOST and the variables below). The alert goes only to the organisation's own
contact (adviser e-mail, else the organisation's e-mail) and holds no details of the incident:
the contact reads them in the tool. Nothing is ever sent to an authority or to the people
affected.

Environment: DSAR_ALERT_SMTP_HOST, DSAR_ALERT_SMTP_PORT (default 587, STARTTLS),
DSAR_ALERT_SMTP_USER, DSAR_ALERT_SMTP_PASSWORD, DSAR_ALERT_FROM.
"""
import os
import smtplib
from email.message import EmailMessage

import i18n
from i18n import N_


def configured(env=None) -> bool:
    env = os.environ if env is None else env
    return bool(env.get("DSAR_ALERT_SMTP_HOST") and env.get("DSAR_ALERT_FROM"))


def recipient(org: dict) -> str:
    return (org.get("adviser_email") or org.get("contact_email") or "").strip()


def message(org: dict, report: dict, sender: str, to: str) -> EmailMessage:
    """The alert e-mail, in the organisation's document language."""
    lang = org.get("document_language") or i18n.document_default(org.get("canton"))
    t = lambda text: i18n.gettext(text, lang)  # noqa: E731
    mail = EmailMessage()
    mail["Subject"] = t(N_("Castrum DPO: new incident report {ref}")).format(ref=report["ref"])
    mail["From"], mail["To"] = sender, to
    mail.set_content(t(N_(
        "A new incident report ({ref}) was received for {name}.\nNoticed on: {noticed}\n\n"
        "Deadlines may already be running. Open Castrum DPO, module Incidents, tab Reports, to "
        "read it and decide.\n\nThis e-mail holds no details of the incident on purpose.")).format(
            ref=report["ref"], name=org["name"],
            noticed=report["noticed_at"][:16].replace("T", " ")))
    return mail


def send_report_alert(org: dict, report: dict, env=None, smtp=smtplib.SMTP) -> str:
    """Send the alert if configured; returns what happened, for the journal."""
    env = os.environ if env is None else env
    if not configured(env):
        return N_("no e-mail alert: not configured")
    to = recipient(org)
    if not to:
        return N_("no e-mail alert: no contact e-mail for the organisation")
    try:
        with smtp(env["DSAR_ALERT_SMTP_HOST"], int(env.get("DSAR_ALERT_SMTP_PORT", "587")),
                  timeout=15) as server:
            server.starttls()
            if env.get("DSAR_ALERT_SMTP_USER"):
                server.login(env["DSAR_ALERT_SMTP_USER"], env.get("DSAR_ALERT_SMTP_PASSWORD", ""))
            server.send_message(message(org, report, env["DSAR_ALERT_FROM"], to))
        return i18n.fmt(N_('e-mail alert sent to {to}'), to=to)
    except (OSError, smtplib.SMTPException) as error:
        return i18n.fmt(N_('e-mail alert failed: {name}'), name=type(error).__name__)

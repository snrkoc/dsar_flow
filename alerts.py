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


def configured(env=None) -> bool:
    env = os.environ if env is None else env
    return bool(env.get("DSAR_ALERT_SMTP_HOST") and env.get("DSAR_ALERT_FROM"))


def recipient(org: dict) -> str:
    return (org.get("adviser_email") or org.get("contact_email") or "").strip()


def message(org: dict, report: dict, sender: str, to: str) -> EmailMessage:
    mail = EmailMessage()
    mail["Subject"] = f"Castrum DPO: new incident report {report['ref']}"
    mail["From"], mail["To"] = sender, to
    mail.set_content(
        f"A new incident report ({report['ref']}) was received for {org['name']}.\n"
        f"Noticed on: {report['noticed_at'][:16].replace('T', ' ')}\n\n"
        "Deadlines may already be running. Open Castrum DPO, module Incidents, tab Reports, "
        "to read it and decide.\n\n"
        "This e-mail holds no details of the incident on purpose.")
    return mail


def send_report_alert(org: dict, report: dict, env=None, smtp=smtplib.SMTP) -> str:
    """Send the alert if configured; returns what happened, for the journal."""
    env = os.environ if env is None else env
    if not configured(env):
        return "no e-mail alert: not configured"
    to = recipient(org)
    if not to:
        return "no e-mail alert: no contact e-mail for the organisation"
    try:
        with smtp(env["DSAR_ALERT_SMTP_HOST"], int(env.get("DSAR_ALERT_SMTP_PORT", "587")),
                  timeout=15) as server:
            server.starttls()
            if env.get("DSAR_ALERT_SMTP_USER"):
                server.login(env["DSAR_ALERT_SMTP_USER"], env.get("DSAR_ALERT_SMTP_PASSWORD", ""))
            server.send_message(message(org, report, env["DSAR_ALERT_FROM"], to))
        return f"e-mail alert sent to {to}"
    except (OSError, smtplib.SMTPException) as error:
        return f"e-mail alert failed: {type(error).__name__}"

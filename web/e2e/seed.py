"""Synthetic accounts for the browser tests (python e2e/seed.py <database path>).

Fictional people and organisations only. Run from web/ with the repo's virtual environment.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from datetime import date, timedelta  # noqa: E402

import auth  # noqa: E402
import storage  # noqa: E402

PASSWORD = "correct horse battery"


def seed(path: str) -> None:
    """A platform admin (with 2FA), two organisations, an Org Admin and a Viewer."""
    db = storage.connect(path)
    root = auth.create_user(db, "root@castrum.test", "Root", PASSWORD, platform_admin=True)
    with db:
        db.execute("UPDATE users SET totp_secret = 'JBSWY3DPEHPK3PXP' WHERE id = ?", (root,))
    auth.create_user(db, "ada@example.test", "Ada Muster", PASSWORD, user_id="ada")
    auth.create_user(db, "vic@example.test", "Vic Viewer", PASSWORD, user_id="vic")
    demo = storage.add_organisation(db, root, "Demo Association", "association", owner="ada")
    storage.add_organisation(db, root, "Second Club", "association", owner="ada")
    storage.add_member(db, demo, "vic", "viewer", "ada")
    fill(db, demo)
    db.close()


def fill(db, org: str) -> None:
    """Two activities (one with health data), a processor abroad without a safeguard, and an
    access request received 27 days ago (answer due within days)."""
    news = storage.add_activity(
        db, org, "ada", "Newsletter", "Send the newsletter", data_subjects=["subscribers"],
        data_categories=[{"category": "identity", "description": "E-mail",
                          "retention": "Until unsubscription"}])
    storage.add_activity(
        db, org, "ada", "Social support", "Support people in need",
        data_subjects=["beneficiaries"], sensitive=["health"],
        data_categories=[{"category": "identity", "description": "Name", "retention": ""}],
        recipients=[{"type": "processors", "detail": "Bexio"}])
    storage.add_processor(db, org, "ada", "Mailchimp", service_type="newsletter",
                          hosting_country="India", activity_ids=[news],
                          data_categories=["identity"])
    storage.add_case(db, "Marie Exemple", date.today() - timedelta(days=27), "both", org_id=org)


if __name__ == "__main__":
    seed(sys.argv[1])

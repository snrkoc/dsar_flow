"""Synthetic accounts for the browser tests (python e2e/seed.py <database path>).

Fictional people and organisations only. Run from web/ with the repo's virtual environment.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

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
    db.close()


if __name__ == "__main__":
    seed(sys.argv[1])

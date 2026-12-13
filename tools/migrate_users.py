"""Move the data made before sign-in existed to real accounts.

Run in the project folder:  python -m tools.migrate_users
1. Copies dsar.db (and dsar_audit.db) to demo_backup/<date-time>/ first. Nothing is deleted.
2. Lists every user name found in the members table and the old DPO team list.
3. For each one, asks for an e-mail (empty = leave it without account; its old journal lines
   stay as written). The account keeps the old name as its id, so all memberships and journal
   lines stay linked to it.
4. For the main account (usually "demo") you choose the password here and may make it the
   platform administrator. The others get a link to choose their own password (written to the
   outbox folder until an e-mail provider exists).
"""
import getpass
import shutil
import sys
from datetime import datetime
from pathlib import Path

import audit
import auth
import mailer
import storage
import support


def backup(path: str) -> Path:
    folder = Path("demo_backup") / datetime.now().strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True, exist_ok=True)
    for name in (path, audit.audit_path(path)):
        if Path(name).exists():
            shutil.copy2(name, folder / Path(name).name)
    return folder


def legacy_users(db) -> list:
    """User names used before accounts existed, without an account yet. The old DPO team
    names come first, flagged."""
    names = {row["user"] for row in db.execute("SELECT DISTINCT user FROM org_members")}
    names |= set(support.DPO_STAFF)
    names -= {"system"}
    return sorted(name for name in names if auth.get_user(db, name) is None)


def migrate_one(db, user_id: str, email: str, name: str, password: str = None,
                platform_admin: bool = False) -> str:
    """Account for an old user name (same id). Returns the id."""
    return auth.create_user(db, email, name or user_id, password, user_id=user_id,
                            platform_admin=platform_admin,
                            castrum_dpo=support.is_dpo_staff(user_id), actor=user_id)


def main(path: str = "dsar.db") -> int:
    folder = backup(path)
    print(f"Backup made in {folder}.")
    db = storage.connect(path)
    todo = legacy_users(db)
    if not todo:
        print("Nothing to migrate: every user name already has an account.")
        return 0
    print("User names found: " + ", ".join(todo))
    for user_id in todo:
        dpo = support.is_dpo_staff(user_id)
        email = input(f"\nE-mail for '{user_id}'{' (Castrum DPO)' if dpo else ''} "
                      "(empty = skip): ").strip()
        if not email:
            continue
        name = input("Name shown in the tool: ").strip() or user_id
        if user_id == storage.DEMO_USER:
            while True:
                password = getpass.getpass(f"Password (at least {auth.MIN_PASSWORD} "
                                           "characters): ")
                problem = auth.password_problem(password, email, name)
                if problem:
                    print(problem)
                elif getpass.getpass("Repeat the password: ") != password:
                    print("The two passwords are not the same.")
                else:
                    break
            admin = input("Make this account the platform administrator? [y/N] ").strip()
            migrate_one(db, user_id, email, name, password, admin.lower().startswith("y"))
            print("Done: sign in with this e-mail and password.")
        else:
            migrate_one(db, user_id, email, name)
            token = auth.request_reset(db, email)
            url = mailer.reset_mail(email.lower(), token, auth.RESET_MINUTES)
            print(f"Done. Link to choose a password (valid {auth.RESET_MINUTES} minutes; "
                  f"also in the outbox folder): {url}")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))

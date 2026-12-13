"""One-time step: give every account an opaque id and re-seal the audit log without names
or e-mails (design "account deletion", decision D3: option A).

Run in the project folder, with the app stopped:  python -m tools.migrate_accounts
1. Copies dsar.db and dsar_audit.db to demo_backup/<date-time>/ first.
2. Replaces each old account id (e-mail or old user name) by a new id a_<16 hex> in every
   table; approvals get the person's name as signature.
3. Rewrites the audit log with the new ids, recomputes the hash chain and adds one line with
   the old head hash. A copy of the old audit file stays next to it for one year; the daily
   job (tools.purge_accounts) removes it then.
Everybody signs in again afterwards. Running it a second time changes nothing.
"""
import sys

import accounts
import audit
import storage
from tools.migrate_users import backup


def main(path: str = "dsar.db") -> int:
    folder = backup(path)
    print(f"Backup: {folder}")
    db = storage.connect(path)
    result = accounts.migrate_ids(db, main_path=path)
    broken = audit.verify_chain(db)
    db.close()
    if not result["mapping"]:
        print("Nothing to do: every account already has an opaque id.")
        return 0
    print(f"{len(result['mapping'])} account(s) got a new id.")
    if result["export"]:
        print(f"Old audit log kept (one year): {result['export']}")
    print("Audit chain: " + ("intact" if broken is None else f"BROKEN at line {broken}"))
    return 0 if broken is None else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))

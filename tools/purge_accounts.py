"""Daily account job: close accounts whose 30-day grace period is over, delete identities
whose 2-year retention is over, remove old audit exports. Every run is logged.

Run in the project folder:  python -m tools.purge_accounts [--dry-run] [--db dsar.db]
On the Mac it can run daily from launchd; in the cloud from the scheduler. The rules are in
accounts.run_purge, so both use the same code.
"""
import argparse
import sys

import accounts
import storage


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", default="dsar.db", help="main database file")
    parser.add_argument("--dry-run", action="store_true",
                        help="only list what would happen; change nothing")
    args = parser.parse_args(argv)
    db = storage.connect(args.db)
    summary = accounts.run_purge(db, dry_run=args.dry_run, main_path=args.db)
    db.close()
    prefix = "Would" if args.dry_run else "Done:"
    print(f"{prefix} close {len(summary['closed'])} account(s), purge "
          f"{len(summary['purged'])} identit(y/ies), remove "
          f"{len(summary['exports_removed'])} old audit export(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

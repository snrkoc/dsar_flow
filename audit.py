"""Central audit log: who did what, when, in which organisation.

Pure logic, no Streamlit. The log lives in its own SQLite file next to the main database
(dsar.db -> dsar_audit.db), attached to the same connection as the schema "audit", so a
business change and its log line are saved together or not at all.

Design choices (OPDo art. 4 para. 4 and 5, applied by choice):
- append-only: this module has no function to change or delete an entry;
- each entry carries a SHA-256 hash of the previous entry, so a removed or changed line is
  detected by verify_chain();
- no content of the personal data itself, only what was done and to which object;
- entries are kept at least one year (RETENTION_DAYS); nothing here deletes them.
"""
import hashlib
from i18n import N_
import json
import os
from datetime import datetime

RETENTION_DAYS = 365
SCHEMA = "audit"
GENESIS = "0" * 64


def audit_path(main_path: str) -> str:
    """File of the audit log for a main database file (':memory:' stays in memory)."""
    if not main_path or main_path == ":memory:":
        return ":memory:"
    root, ext = os.path.splitext(main_path)
    return f"{root}_audit{ext or '.db'}"


def attach(conn, main_path: str) -> None:
    """Attach the audit database to a connection and create its table."""
    attached = {row[1] for row in conn.execute("PRAGMA database_list")}
    if SCHEMA not in attached:
        conn.execute(f"ATTACH DATABASE ? AS {SCHEMA}", (audit_path(main_path),))
    conn.execute(
        f"""CREATE TABLE IF NOT EXISTS {SCHEMA}.audit_log (
               id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
               user_id TEXT, user_name TEXT, role TEXT, org_id TEXT,
               action TEXT NOT NULL, object TEXT, support INTEGER NOT NULL DEFAULT 0,
               prev_hash TEXT NOT NULL, hash TEXT NOT NULL)""")
    conn.execute(f"CREATE INDEX IF NOT EXISTS {SCHEMA}.audit_org ON audit_log (org_id, id)")


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _digest(prev_hash: str, entry: dict) -> str:
    body = json.dumps({k: entry[k] for k in sorted(entry)}, ensure_ascii=False,
                      separators=(",", ":"))
    return hashlib.sha256((prev_hash + body).encode("utf-8")).hexdigest()


FIELDS = ("at", "user_id", "user_name", "role", "org_id", "action", "object", "support")


def record(conn, action: str, user_id: str = None, org_id: str = None, obj: str = None,
           role: str = None, user_name: str = None, support: bool = False,
           at: str = None) -> int:
    """Add one entry. Call it inside the caller's transaction (`with conn:`) when the entry
    belongs to a business change; otherwise it commits on its own."""
    action = (action or "").strip()
    if not action:
        raise ValueError(N_("Audit entry without action"))
    entry = {"at": at or _now(), "user_id": user_id, "user_name": user_name, "role": role,
             "org_id": org_id, "action": action[:500], "object": obj, "support": int(support)}
    in_transaction = conn.in_transaction
    # Take the audit log's write lock BEFORE reading the last hash: with several connections
    # (web API workers), two writers could otherwise read the same last hash and fork the chain.
    # A write statement that changes nothing still takes the lock (and opens the transaction).
    conn.execute(f"UPDATE {SCHEMA}.audit_log SET id = id WHERE 0")
    last = conn.execute(f"SELECT hash FROM {SCHEMA}.audit_log ORDER BY id DESC LIMIT 1"
                        ).fetchone()
    prev_hash = last[0] if last else GENESIS
    digest = _digest(prev_hash, entry)
    cursor = conn.execute(
        f"INSERT INTO {SCHEMA}.audit_log ({', '.join(FIELDS)}, prev_hash, hash) "
        f"VALUES ({', '.join('?' * len(FIELDS))}, ?, ?)",
        (*[entry[f] for f in FIELDS], prev_hash, digest))
    if not in_transaction:
        conn.commit()
    return cursor.lastrowid


def entries(conn, org_id: str = None, platform_only: bool = False, limit: int = 500) -> list:
    """Newest first. org_id: one organisation. platform_only: entries with no organisation
    (sign-ins, accounts, licences), which is all the platform admin may read."""
    query, args = f"SELECT * FROM {SCHEMA}.audit_log", []
    if platform_only:
        query += " WHERE org_id IS NULL"
    elif org_id is not None:
        query += " WHERE org_id = ?"
        args.append(org_id)
    return conn.execute(query + " ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()


def verify_chain(conn):
    """None if the chain is intact, else the id of the first entry that does not match."""
    prev_hash = GENESIS
    for row in conn.execute(f"SELECT * FROM {SCHEMA}.audit_log ORDER BY id"):
        entry = {f: row[f] for f in FIELDS}
        if row["prev_hash"] != prev_hash or row["hash"] != _digest(prev_hash, entry):
            return row["id"]
        prev_hash = row["hash"]
    return None

"""Account deletion for Castrum DPO: who may delete, what happens when, what is kept.

Pure logic, no Streamlit. The screens (modules/account.py, modules/platform.py) and the daily
job (tools/purge_accounts.py) call these functions, so another frontend or a cloud scheduler
can use the same rules.

Lifecycle of an account (design "account deletion and member removal", approved 2026-12-13):
1. active
2. pending (GRACE_DAYS): sign-in blocked, sessions and links ended, memberships closed. The
   platform admin can cancel.
3. closed: password hash, 2FA secret, recovery codes, sessions and links removed; the e-mail
   is freed. Only the identity (name, former e-mail, dates) stays, so the audit log and the
   journals can still say who did what.
4. purged (RETENTION_DAYS after closing): the identity row is deleted. Every place that holds
   the opaque account id then shows "Former user #XXXX".

Why the identity is kept 2 years: proof of who approved or changed what, security
investigations and disputes (FADP art. 6 para. 2 and 3; art. 31 para. 1); at least the
1-year log period of OPDo art. 4 para. 5; shorter than the 3-year period of CO art. 60
para. 1, for proportionality. Then destroyed (FADP art. 6 para. 4).

Approvals keep a "signed as" snapshot (name and role at that moment). It is part of the
organisation's own record and follows the organisation's retention, not the account's.
"""
import os
import re
import shutil
from datetime import datetime, timedelta

import access
import audit
import auth
from i18n import N_

GRACE_DAYS = 30
RETENTION_DAYS = 730          # 2 years (decided by the product owner, 2026-12-13)
RESEAL_EXPORT_DAYS = 365      # sealed copy of the audit log from before the re-seal
ACCOUNT_ID = re.compile(r"\ba_[0-9a-f]{16}\b")

STATUS = {"active": N_("Active"), "pending": N_("Deletion pending"), "closed": N_("Closed")}

# Columns that hold an account id (exact value). Used by the one-time id migration.
USER_REF_COLUMNS = {"user", "user_id", "actor", "author", "granted_by", "ended_by",
                    "created_by", "updated_by", "submitted_by", "reported_by", "closed_by",
                    "triaged_by", "set_by", "deletion_requested_by"}
# Columns that hold a signature (name of the person who approved or confirmed).
SIGNATURE_COLUMNS = {"approved_by", "confirmed_by"}
# Free-text columns that may quote an account id (journals).
TEXT_COLUMNS = {"action", "object"}


def _now() -> datetime:
    return datetime.now().astimezone()


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def create_tables(conn) -> None:
    """Lifecycle columns on the users table (added to databases made before)."""
    columns = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
    for column, kind in (("status", "TEXT NOT NULL DEFAULT 'active'"),
                         ("deletion_requested_at", "TEXT"), ("deletion_requested_by", "TEXT"),
                         ("closes_at", "TEXT"), ("closed_at", "TEXT"), ("purge_after", "TEXT"),
                         ("former_email", "TEXT")):
        if column not in columns:
            conn.execute(f"ALTER TABLE users ADD COLUMN {column} {kind}")


# --- Showing who ------------------------------------------------------------------------------

def is_account_id(value) -> bool:
    return bool(value) and ACCOUNT_ID.fullmatch(str(value)) is not None


def former_label(account_id: str) -> str:
    return f"Former user #{account_id[2:6].upper()}"


def who(conn, value) -> str:
    """The name to show for a value from a *_by / actor / user column. An account id shows
    the account's name, or "Former user #XXXX" once purged; any other text (typed names from
    before sign-in, signatures) is shown as it is."""
    return auth.display_name(conn, str(value)) if value else ""


def humanize(conn, text: str) -> str:
    """Journal text with each account id replaced by the name to show."""
    return ACCOUNT_ID.sub(lambda match: who(conn, match.group(0)), text or "")


def signature(conn, actor: str, org_id: str = None) -> str:
    """What an approval stores as its signer: "Name (Role)" for an account, the actor as it
    is otherwise (databases without accounts, typed names)."""
    user = auth.get_user(conn, actor) if actor else None
    if user is None:
        return actor
    role = access.role(conn, org_id, actor) if org_id else None
    return f"{user['name']} ({access.ROLES[role]})" if role else user["name"]


# --- Checks before deletion -------------------------------------------------------------------

def blockers(conn, user_id: str) -> list:
    """Why the account cannot be deleted now, in plain words (empty list: it can)."""
    problems = []
    user = auth.get_user(conn, user_id)
    if user is None:
        return ["Unknown account"]
    if user["platform_admin"] and not conn.execute(
            "SELECT 1 FROM users WHERE platform_admin = 1 AND active = 1 AND id != ? LIMIT 1",
            (user_id,)).fetchone():
        problems.append("This is the last platform administrator. Make another account "
                        "platform administrator first")
    for row in conn.execute(
            "SELECT o.id, o.name FROM org_members m JOIN organisations o ON o.id = m.org_id "
            "WHERE m.user = ? AND m.role = 'admin' AND m.active = 1 ORDER BY o.name",
            (user_id,)):
        others = conn.execute(
            "SELECT COUNT(*) FROM org_members WHERE org_id = ? AND role = 'admin' AND "
            "active = 1 AND user != ?", (row["id"], user_id)).fetchone()[0]
        members = conn.execute(
            "SELECT COUNT(*) FROM org_members WHERE org_id = ? AND active = 1 AND user != ?",
            (row["id"], user_id)).fetchone()[0]
        if not others and members:
            problems.append(f"Last Org Admin of {row['name']}: name another Org Admin there "
                            "first")
    return problems


def _close_memberships(conn, user_id: str, reason: str, now: str) -> list:
    rows = conn.execute("SELECT org_id FROM org_members WHERE user = ? AND active = 1",
                        (user_id,)).fetchall()
    for row in rows:
        conn.execute("UPDATE org_members SET active = 0, ended_at = ?, ended_by = ?, "
                     "end_reason = ? WHERE org_id = ? AND user = ?",
                     (now, user_id, reason, row["org_id"], user_id))
        conn.execute("INSERT INTO registre_events (org_id, at, actor, action) "
                     "VALUES (?, ?, ?, ?)", (row["org_id"], now, user_id,
                                             f"access of {user_id} closed ({reason})"))
        audit.record(conn, f"member access closed ({reason})", user_id=user_id,
                     org_id=row["org_id"], obj=f"user {user_id}")
    return [row["org_id"] for row in rows]


# --- Lifecycle --------------------------------------------------------------------------------

def request_deletion(conn, user_id: str, actor: str, password: str = None, code: str = None,
                     now: datetime = None) -> str:
    """Start the deletion of an account. The person themselves confirms with their password
    (and 2FA code when it is on); otherwise only the platform admin may do it. Org Admins
    cannot: they close a member's access to their own organisation instead. Returns the date
    on which the account will be closed."""
    now = now or _now()
    user = auth.get_user(conn, user_id)
    if user is None:
        raise auth.AuthError("Unknown account")
    if user["status"] != "active":
        raise auth.AuthError("This account is already being deleted")
    if actor == user_id:
        if not auth.verify_password(conn, user_id, password):
            raise auth.AuthError("The password is not correct")
        if user["totp_secret"] and not auth.check_second_factor(conn, user_id, code, now):
            raise auth.AuthError("The two-step verification code is not correct")
    elif not access.is_platform_admin(conn, actor):
        raise access.AccessDenied("Only the platform administrator or the person themselves "
                                  "can delete an account")
    problems = blockers(conn, user_id)
    if problems:
        raise auth.AuthError(". ".join(problems))
    closes = now + timedelta(days=GRACE_DAYS)
    stamp = _iso(now)
    with conn:
        conn.execute("UPDATE users SET status = 'pending', active = 0, "
                     "deletion_requested_at = ?, deletion_requested_by = ?, closes_at = ? "
                     "WHERE id = ?", (stamp, actor, _iso(closes), user_id))
        conn.execute("UPDATE sessions SET ended_at = ? WHERE user_id = ? AND ended_at IS NULL",
                     (stamp, user_id))
        conn.execute("UPDATE auth_tokens SET revoked_at = ? WHERE (user_id = ? OR email = ?) "
                     "AND used_at IS NULL AND revoked_at IS NULL",
                     (stamp, user_id, user["email"]))
        _close_memberships(conn, user_id, "account deletion", stamp)
        audit.record(conn, "account deletion requested" +
                     (" by the person" if actor == user_id else ""),
                     user_id=actor, obj=f"user {user_id}")
    return closes.date().isoformat()


def cancel_deletion(conn, user_id: str, actor: str, now: datetime = None) -> None:
    """Platform admin, during the grace period: the account and the memberships closed by
    the deletion come back."""
    if not access.is_platform_admin(conn, actor):
        raise access.AccessDenied("Only the platform administrator can cancel a deletion")
    user = auth.get_user(conn, user_id)
    if user is None or user["status"] != "pending":
        raise auth.AuthError("This account has no deletion to cancel")
    stamp = _iso(now or _now())
    with conn:
        conn.execute("UPDATE users SET status = 'active', active = 1, deletion_requested_at = "
                     "NULL, deletion_requested_by = NULL, closes_at = NULL WHERE id = ?",
                     (user_id,))
        rows = conn.execute("SELECT org_id FROM org_members WHERE user = ? AND active = 0 AND "
                            "end_reason = 'account deletion'", (user_id,)).fetchall()
        for row in rows:
            conn.execute("UPDATE org_members SET active = 1, ended_at = NULL, ended_by = NULL,"
                         " end_reason = NULL WHERE org_id = ? AND user = ?",
                         (row["org_id"], user_id))
            conn.execute("INSERT INTO registre_events (org_id, at, actor, action) "
                         "VALUES (?, ?, ?, ?)", (row["org_id"], stamp, actor,
                                                 f"access of {user_id} reopened "
                                                 "(account deletion cancelled)"))
        audit.record(conn, "account deletion cancelled", user_id=actor, obj=f"user {user_id}")


def _close(conn, user, now: datetime) -> None:
    stamp = _iso(now)
    with conn:
        conn.execute(
            "UPDATE users SET status = 'closed', active = 0, password_hash = NULL, "
            "totp_secret = NULL, totp_pending = NULL, failed_count = 0, locked_until = NULL, "
            "last_login_at = NULL, former_email = email, email = NULL, closed_at = ?, "
            "purge_after = ? WHERE id = ?",
            (stamp, _iso(now + timedelta(days=RETENTION_DAYS)), user["id"]))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))
        conn.execute("DELETE FROM recovery_codes WHERE user_id = ?", (user["id"],))
        conn.execute("DELETE FROM auth_tokens WHERE user_id = ? OR email = ?",
                     (user["id"], user["email"]))
        audit.record(conn, "account closed (sign-in data removed)", user_id=access.SYSTEM,
                     obj=f"user {user['id']}")


def _purge(conn, user, now: datetime) -> None:
    with conn:
        conn.execute("DELETE FROM users WHERE id = ?", (user["id"],))
        audit.record(conn, "account purged (identity removed after the retention period)",
                     user_id=access.SYSTEM, obj=f"user {user['id']}")


def due(conn, now: datetime = None) -> dict:
    """What the daily job would do now: {"close": [...], "purge": [...]} of user rows."""
    stamp = _iso(now or _now())
    return {
        "close": conn.execute("SELECT * FROM users WHERE status = 'pending' AND closes_at <= ?"
                              " ORDER BY closes_at", (stamp,)).fetchall(),
        "purge": conn.execute("SELECT * FROM users WHERE status = 'closed' AND purge_after <= ?"
                              " ORDER BY purge_after", (stamp,)).fetchall()}


def run_purge(conn, now: datetime = None, dry_run: bool = False, main_path: str = None) -> dict:
    """The daily job. Closes accounts whose grace period is over and purges identities whose
    retention period is over. Running it twice does nothing new. Every run is logged (one
    summary line), except a dry run, which only reports."""
    now = now or _now()
    todo = due(conn, now)
    old_exports = _old_reseal_exports(main_path, now)
    summary = {"closed": [u["id"] for u in todo["close"]],
               "purged": [u["id"] for u in todo["purge"]],
               "exports_removed": [os.path.basename(p) for p in old_exports]}
    if dry_run:
        return summary
    for user in todo["close"]:
        _close(conn, user, now)
    for user in todo["purge"]:
        _purge(conn, user, now)
    for path in old_exports:
        os.remove(path)
    audit.record(conn, f"purge run: {len(summary['closed'])} closed, "
                       f"{len(summary['purged'])} purged, "
                       f"{len(summary['exports_removed'])} old audit export(s) removed",
                 user_id=access.SYSTEM)
    return summary


def accounts_overview(conn) -> list:
    """All accounts with their lifecycle state, for the platform admin."""
    return conn.execute("SELECT * FROM users ORDER BY status = 'closed', name COLLATE NOCASE"
                        ).fetchall()


# --- One-time migration to opaque account ids --------------------------------------------------

def migrate_ids(conn, main_path: str = None, now: datetime = None) -> dict:
    """Give every account an opaque id (a_ + 16 hex) instead of its e-mail or old user name,
    everywhere the old id was stored, and re-seal the audit log without names or e-mails.

    - columns in USER_REF_COLUMNS (and organisations.owner): old id -> new id;
    - columns in SIGNATURE_COLUMNS: old id -> the person's name (the signature);
    - journal text (TEXT_COLUMNS): an e-mail id -> the new id (short names are left alone,
      a word like "demo" can be part of other text);
    - audit log: same replacements, user_name emptied, hash chain recomputed, then one line
      "audit log re-sealed" with the old head hash and line count. A copy of the old audit
      file is kept next to it for RESEAL_EXPORT_DAYS, then the daily job removes it.
    Returns {"mapping": {old: new}, "export": path or None}. Running it again does nothing."""
    now = now or _now()
    users = conn.execute("SELECT id, name FROM users").fetchall()
    mapping = {u["id"]: auth.new_account_id() for u in users if not is_account_id(u["id"])}
    names = {u["id"]: u["name"] for u in users}
    if not mapping:
        return {"mapping": {}, "export": None}
    export = _export_audit(main_path, now)
    tables = [name for (name,) in conn.execute(
        "SELECT name FROM main.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
    with conn:
        for table in tables:
            columns = {row[1] for row in conn.execute(f"PRAGMA main.table_info({table})")}
            refs = columns & USER_REF_COLUMNS
            if table == "users":
                refs = {"id"}
            if table == "organisations":
                refs = refs | {"owner"}
            for column in refs:
                for old, new in mapping.items():
                    conn.execute(f"UPDATE main.{table} SET {column} = ? WHERE {column} = ?",
                                 (new, old))
            for column in columns & SIGNATURE_COLUMNS:
                for old in mapping:
                    conn.execute(f"UPDATE main.{table} SET {column} = ? WHERE {column} = ?",
                                 (names[old], old))
            for column in columns & TEXT_COLUMNS:
                for old, new in mapping.items():
                    if "@" in old:
                        conn.execute(f"UPDATE main.{table} SET {column} = "
                                     f"replace({column}, ?, ?) WHERE {column} LIKE ?",
                                     (old, new, f"%{old}%"))
        old_head, count = reseal(conn, mapping)
        audit.record(conn, f"audit log re-sealed: account ids instead of names "
                           f"({count} lines, previous head {old_head[:16]})",
                     user_id=access.SYSTEM, obj="audit log")
    return {"mapping": mapping, "export": export}


def reseal(conn, mapping: dict) -> tuple:
    """Replace old ids in the audit log, empty user_name, recompute the chain. Call inside a
    transaction. Returns (previous head hash, number of lines)."""
    schema = audit.SCHEMA
    last = conn.execute(f"SELECT hash FROM {schema}.audit_log ORDER BY id DESC LIMIT 1"
                        ).fetchone()
    old_head = last[0] if last else audit.GENESIS
    conn.execute(f"UPDATE {schema}.audit_log SET user_name = NULL")
    for old, new in mapping.items():
        conn.execute(f"UPDATE {schema}.audit_log SET user_id = ? WHERE user_id = ?", (new, old))
        conn.execute(f"UPDATE {schema}.audit_log SET object = ? WHERE object = ?",
                     (f"user {new}", f"user {old}"))
        if "@" in old:
            for column in ("action", "object"):
                conn.execute(f"UPDATE {schema}.audit_log SET {column} = replace({column}, ?, ?)"
                             f" WHERE {column} LIKE ?", (old, new, f"%{old}%"))
    prev_hash, count = audit.GENESIS, 0
    for row in conn.execute(f"SELECT * FROM {schema}.audit_log ORDER BY id").fetchall():
        entry = {field: row[field] for field in audit.FIELDS}
        digest = audit._digest(prev_hash, entry)
        conn.execute(f"UPDATE {schema}.audit_log SET prev_hash = ?, hash = ? WHERE id = ?",
                     (prev_hash, digest, row["id"]))
        prev_hash, count = digest, count + 1
    return old_head, count


def _export_name(main_path: str, now: datetime) -> str:
    root, ext = os.path.splitext(audit.audit_path(main_path))
    return f"{root}_before_reseal_{now.strftime('%Y%m%d')}{ext}"


def _export_audit(main_path: str, now: datetime):
    if not main_path or main_path == ":memory:":
        return None
    source = audit.audit_path(main_path)
    if not os.path.exists(source):
        return None
    target = _export_name(main_path, now)
    shutil.copy2(source, target)
    return target


def _old_reseal_exports(main_path: str, now: datetime) -> list:
    if not main_path or main_path == ":memory:":
        return []
    root, ext = os.path.splitext(audit.audit_path(main_path))
    folder = os.path.dirname(root) or "."
    prefix = os.path.basename(root) + "_before_reseal_"
    old = []
    for name in os.listdir(folder):
        match = re.fullmatch(re.escape(prefix) + r"(\d{8})" + re.escape(ext), name)
        if match and now.replace(tzinfo=None) - datetime.strptime(match.group(1), "%Y%m%d") \
                >= timedelta(days=RESEAL_EXPORT_DAYS):
            old.append(os.path.join(folder, name))
    return sorted(old)

"""Roles and permissions: who may do what in which organisation.

Pure logic, no Streamlit. storage.py calls check() inside every write (through its journal
helpers), so a screen that forgets to hide a button still cannot change data it should not.

Roles in an organisation (org_members.role):
- admin    "Org Admin": everything an Editor can do, plus members, roles, organisation
             details, support access, deleting the organisation.
- editor   "DPO / Editor": fills, approves and exports all modules.
- reporter "Reporter": submits incident reports and received requests; sees only their own.
- viewer   "Viewer": reads everything (requests and incidents included), changes nothing.

Platform level (users table): the platform admin creates organisations and their first Org
Admin and manages licences, but has no role in a customer organisation, so sees none of its
data, unless the Org Admin grants time-limited support access (support_grants).

Legal basis: OPDo art. 3 para. 1 let. a (access only to the data needed for the task);
FADP art. 9 para. 1 let. a (the processor acts only as the controller may).
"""
from datetime import datetime, timedelta

import audit
from i18n import N_

ROLES = {"admin": N_("Org Admin"), "editor": N_("DPO / Editor"), "reporter": N_("Reporter"),
         "viewer": N_("Viewer")}
ROLE_HELP = {
    "admin": N_("Manages members and organisation settings, and can do everything an editor can."),
    "editor": N_("Fills in and approves all modules, exports PDFs, handles requests and incidents."),
    "reporter": N_("Can only report an incident or pass on a request received from a person."),
    "viewer": N_("Can read everything but change nothing."),
}

# What each kind of write needs. storage.py passes one of these with each journal entry.
NEEDS = {
    "edit": {"admin", "editor"},
    "report": {"admin", "editor", "reporter"},
    "admin": {"admin"},
    "read": {"admin", "editor", "viewer"},  # downloads of stored files (logged)
}

# Pages (menu entries) per role. Reporter pages are the two submission forms.
PAGES = {
    "admin": {"home", "dashboard", "wizard", "gap-analysis", "ropa", "processors", "data-flow",
              "privacy-notices", "requests", "incidents", "security", "dpia", "consent-forms",
              "documents", "members", "account"},
    "editor": {"home", "dashboard", "wizard", "gap-analysis", "ropa", "processors", "data-flow",
               "privacy-notices", "requests", "incidents", "security", "dpia", "consent-forms",
               "documents", "members", "account"},
    "viewer": {"home", "dashboard", "gap-analysis", "ropa", "processors", "data-flow",
               "privacy-notices", "requests", "incidents", "security", "dpia", "consent-forms",
               "documents", "account"},
    "reporter": {"incidents", "report-request", "account"},
}

LICENCE_STATUS = {"trial": N_("Trial"), "active": N_("Active"), "suspended": N_("Suspended (read only)"),
                  "closed": N_("Closed (no access)")}
SUPPORT_MODES = {"read": N_("Read only"), "edit": N_("Read and edit")}
SUPPORT_HOURS = {1: N_("1 hour"), 24: N_("24 hours"), 168: N_("7 days")}
SYSTEM = "system"  # actor of automatic steps (mail intake, reminders)


class AccessDenied(ValueError):
    """A ValueError, so every screen already shows it as 'Not saved: ...'."""


def _now() -> datetime:
    return datetime.now().astimezone()


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def create_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS support_grants (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL, mode TEXT NOT NULL,
               starts_at TEXT NOT NULL, ends_at TEXT NOT NULL, reason TEXT NOT NULL,
               granted_by TEXT NOT NULL, ended_at TEXT, ended_by TEXT)""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS org_licences (
               org_id TEXT PRIMARY KEY, plan TEXT NOT NULL DEFAULT 'standard',
               status TEXT NOT NULL DEFAULT 'active', since TEXT NOT NULL)""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS org_settings (
               org_id TEXT PRIMARY KEY, require_2fa INTEGER NOT NULL DEFAULT 0)""")


def enforced(conn) -> bool:
    """Checks apply once the first account exists. A database from before sign-in (and the
    old tests) has no accounts and stays open, as before."""
    return conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None


def _user(conn, user_id: str):
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def is_platform_admin(conn, user_id: str) -> bool:
    user = _user(conn, user_id)
    return bool(user and user["active"] and user["platform_admin"])


def is_castrum_dpo(conn, user_id: str) -> bool:
    user = _user(conn, user_id)
    return bool(user and user["active"] and user["castrum_dpo"])


def licence(conn, org_id: str) -> str:
    row = conn.execute("SELECT status FROM org_licences WHERE org_id = ?", (org_id,)).fetchone()
    return row["status"] if row else "active"


def active_grant(conn, org_id: str, now: datetime = None):
    """The support access open now for an organisation, or None."""
    now = now or _now()
    return conn.execute("SELECT * FROM support_grants WHERE org_id = ? AND ended_at IS NULL "
                        "AND starts_at <= ? AND ends_at > ? ORDER BY id DESC LIMIT 1",
                        (org_id, _iso(now), _iso(now))).fetchone()


def _member_role(conn, org_id: str, user_id: str):
    row = conn.execute("SELECT role FROM org_members WHERE org_id = ? AND user = ? AND "
                       "active = 1", (org_id, user_id)).fetchone()
    return row["role"] if row else None


def role(conn, org_id: str, user_id: str, now: datetime = None):
    """The role that applies now, or None for no access. A support grant gives platform staff
    'viewer' (read) or 'editor' (edit). A suspended licence makes everyone a viewer; a closed
    one shuts the organisation."""
    if not org_id or not user_id:
        return None
    status = licence(conn, org_id)
    if status == "closed":
        return None
    found = _member_role(conn, org_id, user_id)
    if found is None and (is_platform_admin(conn, user_id) or is_castrum_dpo(conn, user_id)):
        grant = active_grant(conn, org_id, now)
        if grant:
            found = "editor" if grant["mode"] == "edit" else "viewer"
    if found and status == "suspended":
        return "viewer"
    return found


def via_support(conn, org_id: str, user_id: str) -> bool:
    """True when the user works in the organisation only through a support grant."""
    return _member_role(conn, org_id, user_id) is None and role(conn, org_id, user_id) is not None


def can(conn, org_id: str, user_id: str, need: str = "edit") -> bool:
    return role(conn, org_id, user_id) in NEEDS[need]


def may_open(conn, org_id: str, user_id: str, page: str) -> bool:
    current = role(conn, org_id, user_id)
    return bool(current) and page in PAGES[current]


def may_create_org(conn, user_id: str) -> bool:
    return is_platform_admin(conn, user_id) or is_castrum_dpo(conn, user_id)


def may_create_own_org(conn, user_id: str) -> bool:
    """May create an organisation and become its Org Admin (the "New organisation" form).
    Not the platform admin: it creates customers without joining them (Platform page)."""
    return may_create_org(conn, user_id) and not is_platform_admin(conn, user_id)


def check(conn, org_id: str, actor: str, need: str = "edit") -> None:
    """Raise AccessDenied unless `actor` may make this kind of change in `org_id`."""
    if not enforced(conn) or actor == SYSTEM:
        return
    if need == "create_org":
        if may_create_org(conn, actor):
            return
        raise AccessDenied("Only the platform administrator can create an organisation")
    if not can(conn, org_id, actor, need):
        current = role(conn, org_id, actor)
        if current is None:
            raise AccessDenied("You have no access to this organisation")
        if licence(conn, org_id) == "suspended":
            raise AccessDenied("This organisation's licence is suspended: you can read, "
                               "not change")
        raise AccessDenied(f"Your role ({ROLES[current]}) does not allow this change")


def organisations_for(conn, user_id: str) -> list:
    """Ids of the organisations a user may open now (memberships and support grants)."""
    ids = [row["org_id"] for row in conn.execute(
        "SELECT m.org_id FROM org_members m LEFT JOIN org_licences l ON l.org_id = m.org_id "
        "WHERE m.user = ? AND m.active = 1 AND COALESCE(l.status, 'active') != 'closed'",
        (user_id,))]
    if is_platform_admin(conn, user_id) or is_castrum_dpo(conn, user_id):
        now = _iso(_now())
        ids += [row["org_id"] for row in conn.execute(
            "SELECT DISTINCT g.org_id FROM support_grants g LEFT JOIN org_licences l ON "
            "l.org_id = g.org_id WHERE g.ended_at IS NULL AND g.starts_at <= ? AND "
            "g.ends_at > ? AND COALESCE(l.status, 'active') != 'closed'", (now, now))
            if row["org_id"] not in ids]
    return ids


# --- Support access --------------------------------------------------------------------------

def grant_support(conn, org_id: str, actor: str, mode: str, hours: int, reason: str,
                  now: datetime = None) -> int:
    """The Org Admin lets Castrum support into the organisation for a limited time."""
    check(conn, org_id, actor, "admin")
    if mode not in SUPPORT_MODES:
        raise ValueError(N_("Choose read only or read and edit"))
    if hours not in SUPPORT_HOURS:
        raise ValueError(N_("Choose how long support may have access"))
    reason = (reason or "").strip()
    if not reason:
        raise ValueError(N_("Write why support needs access"))
    now = now or _now()
    with conn:
        conn.execute("UPDATE support_grants SET ended_at = ?, ended_by = ? WHERE org_id = ? "
                     "AND ended_at IS NULL", (_iso(now), actor, org_id))
        cursor = conn.execute(
            "INSERT INTO support_grants (org_id, mode, starts_at, ends_at, reason, granted_by)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (org_id, mode, _iso(now), _iso(now + timedelta(hours=hours)), reason[:500], actor))
        audit.record(conn, f"support access granted ({SUPPORT_MODES[mode].lower()}, "
                     f"{SUPPORT_HOURS[hours]}): {reason[:200]}", user_id=actor, org_id=org_id)
    return cursor.lastrowid


def end_support(conn, org_id: str, actor: str) -> None:
    check(conn, org_id, actor, "admin")
    with conn:
        changed = conn.execute("UPDATE support_grants SET ended_at = ?, ended_by = ? WHERE "
                               "org_id = ? AND ended_at IS NULL", (_iso(_now()), actor, org_id)
                               ).rowcount
        if changed:
            audit.record(conn, "support access ended", user_id=actor, org_id=org_id)


def list_grants(conn, org_id: str) -> list:
    return conn.execute("SELECT * FROM support_grants WHERE org_id = ? ORDER BY id DESC",
                        (org_id,)).fetchall()


# --- Licences and organisation settings ------------------------------------------------------

def set_licence(conn, org_id: str, status: str, actor: str, plan: str = None) -> None:
    if not is_platform_admin(conn, actor):
        raise AccessDenied("Only the platform administrator can change a licence")
    if status not in LICENCE_STATUS:
        raise ValueError(N_("Unknown licence status"))
    with conn:
        conn.execute("INSERT INTO org_licences (org_id, plan, status, since) VALUES "
                     "(?, COALESCE(?, 'standard'), ?, ?) ON CONFLICT(org_id) DO UPDATE SET "
                     "status = excluded.status, plan = COALESCE(?, plan), since = excluded.since",
                     (org_id, plan, status, _iso(_now()), plan))
        audit.record(conn, f"licence set to {status}", user_id=actor, obj=f"org {org_id}")


def licence_row(conn, org_id: str):
    return conn.execute("SELECT * FROM org_licences WHERE org_id = ?", (org_id,)).fetchone()


def requires_2fa(conn, org_id: str) -> bool:
    row = conn.execute("SELECT require_2fa FROM org_settings WHERE org_id = ?", (org_id,)
                       ).fetchone()
    return bool(row and row["require_2fa"])


def set_requires_2fa(conn, org_id: str, actor: str, required: bool) -> None:
    check(conn, org_id, actor, "admin")
    with conn:
        conn.execute("INSERT INTO org_settings (org_id, require_2fa) VALUES (?, ?) ON CONFLICT"
                     "(org_id) DO UPDATE SET require_2fa = excluded.require_2fa",
                     (org_id, int(required)))
        audit.record(conn, "2FA " + ("required" if required else "optional") + " for members",
                     user_id=actor, org_id=org_id)

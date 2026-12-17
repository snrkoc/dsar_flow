"""Platform administration (the tool owner): customer organisations, their first Org Admin,
licences, accounts and Castrum DPO links.

Pure logic, no Streamlit. The platform admin sees names, licence status and counts only,
never the content of a customer organisation (FADP art. 9 para. 1 let. a): content needs a
support grant from the customer's Org Admin (access.grant_support).
"""
import access
from i18n import N_
import auth
import storage


def _require_platform_admin(conn, actor: str) -> None:
    if not access.is_platform_admin(conn, actor):
        raise access.AccessDenied("Only the platform administrator can do this")


def overview(conn, actor: str) -> list:
    """One line per organisation: name, licence, members, last sign-in of a member."""
    _require_platform_admin(conn, actor)
    lines = []
    for org in storage.list_organisations(conn):
        licence = access.licence_row(conn, org["id"])
        members = conn.execute(
            "SELECT COUNT(*) AS n, MAX(u.last_login_at) AS last FROM org_members m LEFT JOIN "
            "users u ON u.id = m.user WHERE m.org_id = ? AND m.active = 1", (org["id"],)
        ).fetchone()
        admins = conn.execute("SELECT COUNT(*) FROM org_members WHERE org_id = ? AND role = "
                              "'admin' AND active = 1", (org["id"],)).fetchone()[0]
        lines.append({"org_id": org["id"], "name": org["name"],
                      "status": licence["status"] if licence else "active",
                      "plan": licence["plan"] if licence else "standard",
                      "members": members["n"], "admins": admins,
                      "last_sign_in": members["last"] or "",
                      "invited": len(auth.pending_invitations(conn, org["id"])),
                      "support_open": access.active_grant(conn, org["id"]) is not None})
    return lines


def memberships(conn, actor: str) -> dict:
    """Organisations and role of each account (active memberships only), as one text per user
    id, e.g. "Club Vaud (Org Admin), Other SA (Viewer)". Names and roles only, no content."""
    _require_platform_admin(conn, actor)
    found = {}
    for row in conn.execute(
            "SELECT m.user, m.role, o.name FROM org_members m JOIN organisations o ON "
            "o.id = m.org_id WHERE m.active = 1 ORDER BY o.name"):
        found.setdefault(row["user"], []).append(
            f"{row['name']} ({access.ROLES.get(row['role'], row['role'])})")
    return {user: ", ".join(orgs) for user, orgs in found.items()}


def create_customer(conn, actor: str, name: str, legal_form: str, admin_email: str,
                    status: str = "trial") -> tuple:
    """New customer organisation with no member, a licence, and an invitation for its first
    Org Admin. Returns (org_id, invitation token)."""
    _require_platform_admin(conn, actor)
    auth.clean_email(admin_email)  # check before anything is saved
    org_id = storage.add_organisation(conn, actor, name, legal_form, owner=None)
    access.set_licence(conn, org_id, status, actor)
    token = storage.invite_member(conn, org_id, admin_email, "admin", actor)
    return org_id, token


def invite_first_admin(conn, actor: str, org_id: str, email: str) -> str:
    _require_platform_admin(conn, actor)
    return storage.invite_member(conn, org_id, email, "admin", actor)


def link_castrum_dpo(conn, actor: str, org_id: str, dpo_user: str) -> None:
    """The customer bought human DPO support: our DPO joins as DPO / Editor. The customer
    sees it in Members and can close the access."""
    _require_platform_admin(conn, actor)
    if not access.is_castrum_dpo(conn, dpo_user):
        raise ValueError(N_("This account is not a Castrum DPO"))
    storage.add_member(conn, org_id, dpo_user, "editor", actor)


def create_staff(conn, actor: str, email: str, name: str, castrum_dpo: bool = True) -> str:
    """Account for a Castrum DPO (no password: they get a reset link to choose one). Staff
    sign a confidentiality agreement first (GDPR art. 28 para. 3 let. b)."""
    _require_platform_admin(conn, actor)
    user_id = auth.create_user(conn, email, name, castrum_dpo=castrum_dpo, actor=actor)
    return user_id

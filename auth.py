"""Accounts and sign-in for Castrum DPO.

Pure logic, no Streamlit: the sign-in screens (auth_ui.py) and the command line tools use it,
so another frontend can replace Streamlit without touching these rules.

- Passwords: at least 12 characters, not a common password, stored only as an Argon2id hash.
- Sign-in: same answer for an unknown e-mail and a wrong password; 5 failures lock the account
  for 15 minutes.
- Two-step verification (2FA): authenticator app code (TOTP) or one of 10 recovery codes.
  Required for the platform admin and Castrum DPO staff; optional for others, unless their
  organisation requires it.
- Sessions: end after 30 minutes without activity and after 12 hours in any case.
- Links (password reset, invitation): random 32-byte tokens; only their SHA-256 is stored.
  Reset: 60 minutes, single use. Invitation: 7 days, single use.
Every security event goes to the audit log (audit.py).

Legal basis: FADP art. 8 para. 1 and 2; OPDo art. 3 para. 1 let. a and c.
"""
import hashlib
from i18n import N_
import re
import secrets
from datetime import datetime, timedelta

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

import audit
import i18n

MIN_PASSWORD = 12
MAX_PASSWORD = 200
MAX_FAILURES = 5
LOCK_MINUTES = 15
IDLE_MINUTES = 30
SESSION_HOURS = 12
RESET_MINUTES = 60
PENDING_MINUTES = 10  # between the password step and the 2FA step (web API)
PENDING_KINDS = ("signin_code", "signin_setup")
INVITE_DAYS = 7
RECOVERY_CODES = 10
ISSUER = "Castrum DPO"

_hasher = PasswordHasher()  # Argon2id with the library's current recommended parameters
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")

# A short list of passwords that are always tried first. Longer lists can be added later.
COMMON_PASSWORDS = {
    "123456789012", "1234567890123", "password1234", "passwort1234", "motdepasse123",
    "qwertyuiopas", "qwertzuiopü", "azertyuiopqs", "iloveyou1234", "admin1234567",
    "administrator", "welcome12345", "letmein12345", "changeme1234", "password12345",
    "aaaaaaaaaaaa", "111111111111", "000000000000", "abcdefghijkl", "abc123456789",
    "castrumdpo123", "castrum12345", "switzerland1", "schweiz12345", "suisse123456",
    "lausanne1234", "zurich123456", "geneve123456", "dataprotection", "privacy12345",
}


class AuthError(ValueError):
    """A sign-in or account action that cannot be done; the message can be shown as is."""


def _now() -> datetime:
    return datetime.now().astimezone()


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def _parse(text: str) -> datetime:
    return datetime.fromisoformat(text)


def _token_hash(token: str) -> str:
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def create_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS users (
               id TEXT PRIMARY KEY, email TEXT UNIQUE COLLATE NOCASE, name TEXT NOT NULL,
               password_hash TEXT, totp_secret TEXT, totp_pending TEXT,
               platform_admin INTEGER NOT NULL DEFAULT 0, castrum_dpo INTEGER NOT NULL DEFAULT 0,
               active INTEGER NOT NULL DEFAULT 1, failed_count INTEGER NOT NULL DEFAULT 0,
               locked_until TEXT, created_at TEXT NOT NULL, last_login_at TEXT)""")
    user_columns = [row["name"] for row in conn.execute("PRAGMA table_info(users)")]
    if "language" not in user_columns:  # language of the screens and of e-mails to the user
        conn.execute("ALTER TABLE users ADD COLUMN language TEXT")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS sessions (
               token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, created_at TEXT NOT NULL,
               last_seen TEXT NOT NULL, expires_at TEXT NOT NULL, ended_at TEXT)""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS auth_tokens (
               token_hash TEXT PRIMARY KEY, kind TEXT NOT NULL, user_id TEXT, email TEXT,
               org_id TEXT, role TEXT, created_by TEXT, created_at TEXT NOT NULL,
               expires_at TEXT NOT NULL, used_at TEXT, revoked_at TEXT)""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS recovery_codes (
               user_id TEXT NOT NULL, code_hash TEXT NOT NULL, used_at TEXT,
               PRIMARY KEY (user_id, code_hash))""")


def new_account_id() -> str:
    """Opaque id of a new account: "a_" and 16 hex characters. Histories and the audit log
    store this id, never the e-mail, so a deleted person can be removed from them without
    rewriting the log (accounts.py)."""
    return "a_" + secrets.token_hex(8)


def accounts_exist(conn) -> bool:
    """False only for a database made before sign-in existed (and in old tests)."""
    return conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None


# --- Checks ----------------------------------------------------------------------------------

def clean_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not _EMAIL.match(email) or len(email) > 254:
        raise AuthError(N_("Enter a valid e-mail address"))
    return email


def clean_name(name: str) -> str:
    name = (name or "").strip()
    if not name or _CONTROL.search(name) or len(name) > 100:
        raise AuthError(N_("Enter your name (at most 100 characters)"))
    return name


def password_problem(password: str, email: str = "", name: str = "") -> str | None:
    """Why a new password is refused, in plain words, or None if it is fine."""
    password = password or ""
    if len(password) < MIN_PASSWORD:
        return i18n.fmt(N_("The password needs at least {count} characters"),
                        count=MIN_PASSWORD)
    if len(password) > MAX_PASSWORD:
        return i18n.fmt(N_("The password may have at most {count} characters"),
                        count=MAX_PASSWORD)
    lowered = password.lower()
    if lowered in COMMON_PASSWORDS or len(set(lowered)) < 4:
        return N_("This password is too common or too simple. Choose another one")
    local = (email or "").split("@")[0].lower()
    if (local and len(local) >= 4 and local in lowered) or \
            (name and len(name) >= 4 and name.lower().replace(" ", "") in lowered):
        return N_("The password must not contain your name or e-mail")
    return None


def _hash_password(password: str) -> str:
    return _hasher.hash(password)


def _check_password(stored_hash: str, password: str) -> bool:
    if not stored_hash:
        return False
    try:
        return _hasher.verify(stored_hash, password or "")
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


# --- Accounts --------------------------------------------------------------------------------

def get_user(conn, user_id: str):
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def find_by_email(conn, email: str):
    return conn.execute("SELECT * FROM users WHERE email = ? COLLATE NOCASE",
                        ((email or "").strip().lower(),)).fetchone()


def display_name(conn, user_id: str) -> str:
    """Name to show for a stored user id: the account's name; "Former user #XXXX" for an
    account id whose identity was purged (accounts.py); other text as it is."""
    row = get_user(conn, user_id) if user_id else None
    if row:
        return row["name"]
    if user_id and re.fullmatch(r"a_[0-9a-f]{16}", user_id):
        return f"Former user #{user_id[2:6].upper()}"
    return user_id or ""


def list_users(conn) -> list:
    return conn.execute("SELECT * FROM users ORDER BY name COLLATE NOCASE").fetchall()


def create_user(conn, email: str, name: str, password: str = None, user_id: str = None,
                platform_admin: bool = False, castrum_dpo: bool = False,
                actor: str = None) -> str:
    """New account with an opaque id (new_account_id); user_id is only given by old tools
    and tests. Without password the person sets it through an invitation or reset link."""
    email, name = clean_email(email), clean_name(name)
    if find_by_email(conn, email):
        raise AuthError(N_("An account with this e-mail already exists"))
    user_id = (user_id or new_account_id()).strip()
    if get_user(conn, user_id):
        raise AuthError(N_("This account already exists"))
    if password is not None:
        problem = password_problem(password, email, name)
        if problem:
            raise AuthError(problem)
    with conn:
        conn.execute(
            "INSERT INTO users (id, email, name, password_hash, platform_admin, castrum_dpo,"
            " created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, email, name, _hash_password(password) if password else None,
             int(platform_admin), int(castrum_dpo), _iso(_now())))
        flags = [f for f, on in (("platform admin", platform_admin),
                                 ("Castrum DPO", castrum_dpo)) if on]
        audit.record(conn, "account created" + (f" ({', '.join(flags)})" if flags else ""),
                     user_id=actor or user_id, obj=f"user {user_id}")
    return user_id


def set_flags(conn, user_id: str, actor: str, platform_admin: bool = None,
              castrum_dpo: bool = None) -> None:
    changes = {k: int(v) for k, v in (("platform_admin", platform_admin),
                                      ("castrum_dpo", castrum_dpo)) if v is not None}
    if not changes or not get_user(conn, user_id):
        return
    with conn:
        conn.execute(f"UPDATE users SET {', '.join(f'{k} = ?' for k in changes)} WHERE id = ?",
                     (*changes.values(), user_id))
        audit.record(conn, "account flags changed: " + ", ".join(
            f"{k}={'yes' if v else 'no'}" for k, v in changes.items()),
            user_id=actor, obj=f"user {user_id}")


def set_active(conn, user_id: str, active: bool, actor: str) -> None:
    """Disable or enable a whole account (platform admin). Disabling ends its sessions."""
    user = get_user(conn, user_id)
    if not user:
        raise AuthError(N_("Unknown account"))
    if user["status"] != "active":
        raise AuthError(N_("This account is being deleted: cancel the deletion first"))
    if not active and user_id == actor:
        raise AuthError(N_("You cannot disable your own account"))
    with conn:
        conn.execute("UPDATE users SET active = ? WHERE id = ?", (int(active), user_id))
        if not active:
            _end_all(conn, user_id)
        audit.record(conn, "account enabled" if active else "account disabled",
                     user_id=actor, obj=f"user {user_id}")


def rename(conn, user_id: str, name: str) -> None:
    name = clean_name(name)
    with conn:
        conn.execute("UPDATE users SET name = ? WHERE id = ?", (name, user_id))
        audit.record(conn, "name changed", user_id=user_id, obj=f"user {user_id}")


def set_language(conn, user_id: str, lang: str) -> None:
    """Language of the screens and of the e-mails sent to this user ("en" or "fr")."""
    if lang not in i18n.LANGUAGES:
        raise ValueError(N_("Unknown language"))
    with conn:
        conn.execute("UPDATE users SET language = ? WHERE id = ?", (lang, user_id))


def change_password(conn, user_id: str, current: str, new: str) -> None:
    user = get_user(conn, user_id)
    if not user or not _check_password(user["password_hash"], current):
        raise AuthError(N_("The current password is not correct"))
    _set_password(conn, user, new, "password changed")


def _set_password(conn, user, new: str, action: str) -> None:
    problem = password_problem(new, user["email"], user["name"])
    if problem:
        raise AuthError(problem)
    with conn:
        conn.execute("UPDATE users SET password_hash = ?, failed_count = 0, locked_until = NULL"
                     " WHERE id = ?", (_hash_password(new), user["id"]))
        _end_all(conn, user["id"])
        audit.record(conn, action, user_id=user["id"], obj=f"user {user['id']}")


def verify_password(conn, user_id: str, password: str) -> bool:
    """For actions that ask for the password again (delete an organisation, turn off 2FA)."""
    user = get_user(conn, user_id)
    ok = bool(user) and _check_password(user["password_hash"], password)
    if not ok:
        audit.record(conn, "password re-check failed", user_id=user_id)
    return ok


# --- Sign-in ---------------------------------------------------------------------------------

def needs_second_factor(conn, user) -> bool:
    return bool(user["totp_secret"])


def must_set_up_2fa(conn, user) -> bool:
    """True when the account may not work without 2FA and has none yet."""
    if user["totp_secret"]:
        return False
    if user["platform_admin"] or user["castrum_dpo"]:
        return True
    row = conn.execute(
        "SELECT 1 FROM org_members m JOIN org_settings s ON s.org_id = m.org_id "
        "WHERE m.user = ? AND m.active = 1 AND s.require_2fa = 1 LIMIT 1",
        (user["id"],)).fetchone()
    return row is not None


SIGN_IN_FAILED = N_("E-mail or password not correct")


def check_password_step(conn, email: str, password: str, now: datetime = None) -> str:
    """First step of sign-in. Returns the user id, or raises AuthError with a message that
    does not tell whether the e-mail exists."""
    now = now or _now()
    user = find_by_email(conn, email)
    if user is None:
        _check_password(_DUMMY_HASH, password)  # same work, so timing does not tell
        audit.record(conn, "sign-in failed (unknown e-mail)")
        raise AuthError(SIGN_IN_FAILED)
    if user["locked_until"] and _parse(user["locked_until"]) > now:
        audit.record(conn, "sign-in refused (locked)", user_id=user["id"])
        raise AuthError(i18n.fmt(N_("Too many attempts. Try again in {minutes} minutes, or "
                                    "reset your password"), minutes=LOCK_MINUTES))
    if not _check_password(user["password_hash"], password):
        failures = user["failed_count"] + 1
        locked = _iso(now + timedelta(minutes=LOCK_MINUTES)) if failures >= MAX_FAILURES \
            else None
        with conn:
            conn.execute("UPDATE users SET failed_count = ?, locked_until = ? WHERE id = ?",
                         (0 if locked else failures, locked, user["id"]))
            audit.record(conn, "account locked for 15 minutes" if locked else "sign-in failed",
                         user_id=user["id"])
        raise AuthError(SIGN_IN_FAILED)
    if not user["active"]:
        audit.record(conn, "sign-in refused (account disabled)", user_id=user["id"])
        if user["status"] == "pending":
            raise AuthError(i18n.fmt(N_("This account is being deleted. To keep it, contact "
                                        "info@alpinelegalcyber.ch before {date}"),
                                     date=user["closes_at"][:10]))
        raise AuthError(N_("This account is disabled. Contact your administrator"))
    return user["id"]


def check_second_factor(conn, user_id: str, code: str, now: datetime = None) -> bool:
    """Authenticator code (6 digits) or an unused recovery code. Failures count towards the
    lock like wrong passwords; a locked account is refused without checking the code."""
    user = get_user(conn, user_id)
    code = re.sub(r"\s", "", code or "")
    if user and user["locked_until"] and _parse(user["locked_until"]) > (now or _now()):
        audit.record(conn, "2FA code refused (locked)", user_id=user_id)
        return False
    ok = False
    if user and user["totp_secret"] and re.fullmatch(r"\d{6}", code):
        ok = pyotp.TOTP(user["totp_secret"]).verify(code, for_time=now, valid_window=1)
    elif user and code:
        row = conn.execute("SELECT 1 FROM recovery_codes WHERE user_id = ? AND code_hash = ?"
                           " AND used_at IS NULL", (user_id, _token_hash(code.lower()))
                           ).fetchone()
        if row:
            with conn:
                conn.execute("UPDATE recovery_codes SET used_at = ? WHERE user_id = ? AND "
                             "code_hash = ?", (_iso(_now()), user_id, _token_hash(code.lower())))
                audit.record(conn, "recovery code used", user_id=user_id)
            ok = True
    if not ok and user:
        failures = user["failed_count"] + 1
        locked = _iso(_now() + timedelta(minutes=LOCK_MINUTES)) if failures >= MAX_FAILURES \
            else None
        with conn:
            conn.execute("UPDATE users SET failed_count = ?, locked_until = ? WHERE id = ?",
                         (0 if locked else failures, locked, user_id))
            audit.record(conn, "2FA code wrong" + (", account locked" if locked else ""),
                         user_id=user_id)
    return ok


def start_session(conn, user_id: str, now: datetime = None) -> str:
    """After all checks passed. Returns the session token for the browser session."""
    now = now or _now()
    token = secrets.token_urlsafe(32)
    with conn:
        conn.execute("INSERT INTO sessions (token_hash, user_id, created_at, last_seen, "
                     "expires_at) VALUES (?, ?, ?, ?, ?)",
                     (_token_hash(token), user_id, _iso(now), _iso(now),
                      _iso(now + timedelta(hours=SESSION_HOURS))))
        conn.execute("UPDATE users SET failed_count = 0, locked_until = NULL, last_login_at = ?"
                     " WHERE id = ?", (_iso(now), user_id))
        audit.record(conn, "signed in", user_id=user_id)
    return token


def start_pending(conn, user_id: str, kind: str, now: datetime = None) -> str:
    """After a correct password, when a second step is still needed ("signin_code": enter the
    2FA code; "signin_setup": set 2FA up first). Returns a short-lived token for that step
    only; it opens no session. Earlier unused tokens of the user are revoked."""
    if kind not in PENDING_KINDS:
        raise ValueError(f"unknown step {kind!r}")
    now = now or _now()
    token = secrets.token_urlsafe(32)
    with conn:
        conn.execute("UPDATE auth_tokens SET revoked_at = ? WHERE kind IN (?, ?) AND user_id = ?"
                     " AND used_at IS NULL AND revoked_at IS NULL",
                     (_iso(now), *PENDING_KINDS, user_id))
        conn.execute("INSERT INTO auth_tokens (token_hash, kind, user_id, created_at, expires_at)"
                     " VALUES (?, ?, ?, ?, ?)",
                     (_token_hash(token), kind, user_id, _iso(now),
                      _iso(now + timedelta(minutes=PENDING_MINUTES))))
    return token


def pending_user(conn, token: str, kind: str, now: datetime = None):
    """The user waiting at step `kind` with this token, or None (wrong, used, expired, or the
    account is disabled meanwhile)."""
    if not token or kind not in PENDING_KINDS:
        return None
    row = _valid_token(conn, token, kind, now)
    user = get_user(conn, row["user_id"]) if row else None
    return user if user is not None and user["active"] else None


def end_pending(conn, token: str, now: datetime = None) -> None:
    """The second step is done (or abandoned): the token cannot be used again."""
    if token:
        with conn:
            conn.execute("UPDATE auth_tokens SET used_at = ? WHERE token_hash = ? AND kind IN "
                         "(?, ?)", (_iso(now or _now()), _token_hash(token), *PENDING_KINDS))


def session_user(conn, token: str, now: datetime = None):
    """The signed-in user of a session token, or None if the session is over (idle, too old,
    signed out, account disabled). Refreshes the idle timer."""
    if not token:
        return None
    now = now or _now()
    row = conn.execute("SELECT * FROM sessions WHERE token_hash = ?", (_token_hash(token),)
                       ).fetchone()
    if row is None or row["ended_at"]:
        return None
    idle = now - _parse(row["last_seen"]) > timedelta(minutes=IDLE_MINUTES)
    if idle or now >= _parse(row["expires_at"]):
        with conn:
            conn.execute("UPDATE sessions SET ended_at = ? WHERE token_hash = ?",
                         (_iso(now), row["token_hash"]))
            audit.record(conn, "session ended (inactive 30 minutes)" if idle
                         else "session ended (12 hours)", user_id=row["user_id"])
        return None
    user = get_user(conn, row["user_id"])
    if user is None or not user["active"]:
        return None
    with conn:
        conn.execute("UPDATE sessions SET last_seen = ? WHERE token_hash = ?",
                     (_iso(now), row["token_hash"]))
    return user


def end_session(conn, token: str) -> None:
    row = conn.execute("SELECT user_id FROM sessions WHERE token_hash = ? AND ended_at IS NULL",
                       (_token_hash(token),)).fetchone()
    if row:
        with conn:
            conn.execute("UPDATE sessions SET ended_at = ? WHERE token_hash = ?",
                         (_iso(_now()), _token_hash(token)))
            audit.record(conn, "signed out", user_id=row["user_id"])


def _end_all(conn, user_id: str) -> None:
    conn.execute("UPDATE sessions SET ended_at = ? WHERE user_id = ? AND ended_at IS NULL",
                 (_iso(_now()), user_id))


# --- Two-step verification (TOTP) ------------------------------------------------------------

def begin_totp(conn, user_id: str) -> tuple:
    """New secret, kept aside until confirmed with a first code. Returns (secret, uri) for the
    authenticator app."""
    user = get_user(conn, user_id)
    secret = pyotp.random_base32()
    with conn:
        conn.execute("UPDATE users SET totp_pending = ? WHERE id = ?", (secret, user_id))
    uri = pyotp.TOTP(secret).provisioning_uri(name=user["email"], issuer_name=ISSUER)
    return secret, uri


def confirm_totp(conn, user_id: str, code: str, now: datetime = None) -> list:
    """Turns on 2FA when the code from the app is right. Returns the recovery codes, shown
    once only."""
    user = get_user(conn, user_id)
    secret = user["totp_pending"] if user else None
    code = re.sub(r"\s", "", code or "")
    if not secret or not pyotp.TOTP(secret).verify(code, for_time=now, valid_window=1):
        raise AuthError(N_("The code is not correct. Check the time on your phone and try again"))
    codes = [f"{secrets.token_hex(3)}-{secrets.token_hex(3)}" for _ in range(RECOVERY_CODES)]
    with conn:
        conn.execute("UPDATE users SET totp_secret = ?, totp_pending = NULL WHERE id = ?",
                     (secret, user_id))
        conn.execute("DELETE FROM recovery_codes WHERE user_id = ?", (user_id,))
        conn.executemany("INSERT INTO recovery_codes (user_id, code_hash) VALUES (?, ?)",
                         [(user_id, _token_hash(c)) for c in codes])
        audit.record(conn, "2FA turned on", user_id=user_id)
    return codes


def disable_totp(conn, user_id: str, password: str) -> None:
    user = get_user(conn, user_id)
    if must_set_up_2fa(conn, {**dict(user), "totp_secret": None}):
        raise AuthError(N_("Two-step verification is required for your account"))
    if not _check_password(user["password_hash"], password):
        audit.record(conn, "2FA turn-off refused (wrong password)", user_id=user_id)
        raise AuthError(N_("The password is not correct"))
    with conn:
        conn.execute("UPDATE users SET totp_secret = NULL, totp_pending = NULL WHERE id = ?",
                     (user_id,))
        conn.execute("DELETE FROM recovery_codes WHERE user_id = ?", (user_id,))
        audit.record(conn, "2FA turned off", user_id=user_id)


def recovery_codes_left(conn, user_id: str) -> int:
    return conn.execute("SELECT COUNT(*) FROM recovery_codes WHERE user_id = ? AND used_at IS "
                        "NULL", (user_id,)).fetchone()[0]


# --- Password reset --------------------------------------------------------------------------

def request_reset(conn, email: str, now: datetime = None):
    """Token for a reset link, or None when there is no active account for this e-mail. The
    screen shows the same message in both cases."""
    now = now or _now()
    user = find_by_email(conn, email)
    if user is None or not user["active"]:
        audit.record(conn, "password reset asked (no active account)")
        return None
    token = secrets.token_urlsafe(32)
    with conn:
        conn.execute("UPDATE auth_tokens SET revoked_at = ? WHERE kind = 'reset' AND "
                     "user_id = ? AND used_at IS NULL AND revoked_at IS NULL",
                     (_iso(now), user["id"]))
        conn.execute("INSERT INTO auth_tokens (token_hash, kind, user_id, email, created_at, "
                     "expires_at) VALUES (?, 'reset', ?, ?, ?, ?)",
                     (_token_hash(token), user["id"], user["email"], _iso(now),
                      _iso(now + timedelta(minutes=RESET_MINUTES))))
        audit.record(conn, "password reset link created", user_id=user["id"])
    return token


def _valid_token(conn, token: str, kind: str, now: datetime = None):
    now = now or _now()
    row = conn.execute("SELECT * FROM auth_tokens WHERE token_hash = ? AND kind = ?",
                       (_token_hash(token), kind)).fetchone()
    if row is None or row["used_at"] or row["revoked_at"] or _parse(row["expires_at"]) <= now:
        return None
    return row


def reset_password(conn, token: str, new_password: str, now: datetime = None) -> str:
    row = _valid_token(conn, token, "reset", now)
    if row is None:
        raise AuthError(N_("This link has expired or was already used. Ask for a new one"))
    user = get_user(conn, row["user_id"])
    _set_password(conn, user, new_password, "password reset")
    with conn:
        conn.execute("UPDATE auth_tokens SET used_at = ? WHERE token_hash = ?",
                     (_iso(_now()), row["token_hash"]))
    return user["id"]


# --- Invitations -----------------------------------------------------------------------------

def create_invitation(conn, email: str, org_id: str, role: str, created_by: str,
                      now: datetime = None) -> str:
    """Token for an invitation link. Rights are checked by the caller (access.py)."""
    now = now or _now()
    email = clean_email(email)
    token = secrets.token_urlsafe(32)
    with conn:
        conn.execute("UPDATE auth_tokens SET revoked_at = ? WHERE kind = 'invite' AND "
                     "email = ? AND org_id IS ? AND used_at IS NULL AND revoked_at IS NULL",
                     (_iso(now), email, org_id))
        conn.execute("INSERT INTO auth_tokens (token_hash, kind, email, org_id, role, "
                     "created_by, created_at, expires_at) VALUES (?, 'invite', ?, ?, ?, ?, ?, ?)",
                     (_token_hash(token), email, org_id, role, created_by, _iso(now),
                      _iso(now + timedelta(days=INVITE_DAYS))))
        audit.record(conn, f"invitation sent as {role}", user_id=created_by, org_id=org_id,
                     obj=f"invitation {_token_hash(token)[:12]}")
    return token


def invitation(conn, token: str, now: datetime = None):
    """The open invitation for a token, or None."""
    return _valid_token(conn, token, "invite", now)


def pending_invitations(conn, org_id: str) -> list:
    return conn.execute("SELECT email, role, created_by, created_at, expires_at, token_hash "
                        "FROM auth_tokens WHERE kind = 'invite' AND org_id IS ? AND used_at IS "
                        "NULL AND revoked_at IS NULL AND expires_at > ? ORDER BY created_at",
                        (org_id, _iso(_now()))).fetchall()


def revoke_invitation(conn, token_hash: str, actor: str) -> None:
    row = conn.execute("SELECT * FROM auth_tokens WHERE token_hash = ? AND kind = 'invite'",
                       (token_hash,)).fetchone()
    if row is None:
        return
    with conn:
        conn.execute("UPDATE auth_tokens SET revoked_at = ? WHERE token_hash = ?",
                     (_iso(_now()), token_hash))
        audit.record(conn, "invitation withdrawn", user_id=actor, org_id=row["org_id"],
                     obj=f"invitation {token_hash[:12]}")


def accept_invitation(conn, token: str, name: str = None, password: str = None,
                      now: datetime = None) -> dict:
    """New account: name and password are set here. Existing account: the password must be
    the account's password. Returns {"user_id", "org_id", "role"}; the caller adds the
    membership (storage.add_member) in the same step."""
    row = invitation(conn, token, now)
    if row is None:
        raise AuthError(N_("This invitation has expired or was already used. Ask for a new one"))
    user = find_by_email(conn, row["email"])
    if user is None:
        user_id = create_user(conn, row["email"], name, password)
    else:
        if not user["active"]:
            raise AuthError(N_("This account is disabled. Contact your administrator"))
        if user["password_hash"] is None:  # account made by the migration, no password yet
            _set_password(conn, user, password, "password set from invitation")
        elif not _check_password(user["password_hash"], password):
            raise AuthError(N_("The password is not correct"))
        user_id = user["id"]
    with conn:
        conn.execute("UPDATE auth_tokens SET used_at = ? WHERE token_hash = ?",
                     (_iso(_now()), row["token_hash"]))
        audit.record(conn, f"invitation accepted as {row['role']}", user_id=user_id,
                     org_id=row["org_id"])
    return {"user_id": user_id, "org_id": row["org_id"], "role": row["role"]}


_DUMMY_HASH = _hasher.hash("not-a-real-password-for-timing")

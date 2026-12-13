"""Test helper: an AppTest that is already signed in, as the app now requires sign-in.

Accounts are made on the fly in the test's own database (a temporary folder). "demo" is the
platform administrator (so it may create organisations, as in the old tests) and "dpo" a
Castrum DPO; both get a 2FA secret, since 2FA is required for them.
"""
import pyotp
from streamlit.testing.v1 import AppTest

import auth
import storage

PASSWORD = "test horse battery staple"
FLAGS = {"root": {"platform_admin": True}, "demo": {"castrum_dpo": True}, "dpo": {"castrum_dpo": True}}


def ensure_user(db, user_id: str, **flags) -> str:
    if auth.get_user(db, user_id) is None:
        flags = flags or FLAGS.get(user_id, {})
        auth.create_user(db, f"{user_id}@example.ch", user_id.capitalize(), PASSWORD,
                         user_id=user_id, **flags)
        if flags:
            with db:
                db.execute("UPDATE users SET totp_secret = ? WHERE id = ?",
                           (pyotp.random_base32(), user_id))
    return user_id


def sign_in(app: AppTest, user_id: str = "demo", **flags) -> AppTest:
    db = storage.connect()
    ensure_user(db, user_id, **flags)
    app.session_state["auth"] = auth.start_session(db, user_id)
    db.close()
    return app


def app(path: str, user_id: str = "demo", timeout: int = 30) -> AppTest:
    return sign_in(AppTest.from_file(path, default_timeout=timeout), user_id)

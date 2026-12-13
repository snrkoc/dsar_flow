"""Create the platform administrator account (the tool owner).

Run in the project folder:  python -m tools.create_admin
The password is typed in the terminal and never shown or stored in plain text. There is no
default password. Two-step verification is set up at the first sign-in (required).
"""
import getpass
import sys

import auth
import storage


def create(db, email: str, name: str, password: str) -> str:
    existing = auth.find_by_email(db, email)
    if existing:
        auth.set_flags(db, existing["id"], existing["id"], platform_admin=True)
        return existing["id"]
    return auth.create_user(db, email, name, password, platform_admin=True)


def main(path: str = "dsar.db") -> int:
    db = storage.connect(path)
    print("Create the platform administrator of Castrum DPO.")
    email = input("E-mail: ").strip()
    if auth.find_by_email(db, email):
        create(db, email, "", "")
        print("This account exists: it is now also the platform administrator.")
        return 0
    name = input("Your name: ").strip()
    while True:
        password = getpass.getpass(f"Password (at least {auth.MIN_PASSWORD} characters): ")
        problem = auth.password_problem(password, email, name)
        if problem:
            print(problem)
            continue
        if getpass.getpass("Repeat the password: ") != password:
            print("The two passwords are not the same.")
            continue
        break
    try:
        create(db, email, name, password)
    except ValueError as error:
        print(f"Not created: {error}")
        return 1
    print("Done. Start the app (streamlit run app.py) and sign in; you will set up two-step "
          "verification then.")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))

"""Start a clean demo: move the database and the inbox into demo_backup/ and write the three
demo messages (anna, marc, lea). Nothing is deleted.

    python3 reset_demo.py
"""
import shutil
from datetime import datetime
from pathlib import Path

import intake

HERE = Path(__file__).parent


def reset(base: Path = HERE, now: datetime = None) -> Path:
    """Returns the backup folder. The old data stays there, in case it is needed."""
    now = now or datetime.now()
    backup = base / "demo_backup" / now.strftime("%Y%m%d-%H%M%S")
    backup.mkdir(parents=True)
    database = base / "dsar.db"
    if database.exists():
        shutil.move(str(database), backup / "dsar.db")
    inbox = base / "inbox"
    if inbox.exists():
        shutil.move(str(inbox), backup / "inbox")
    intake.create_demo_messages(inbox)
    return backup


if __name__ == "__main__":
    folder = reset()
    print(f"Old data moved to {folder}")
    print("Three demo messages are in inbox/. Open the app and press Check inbox.")

"""Create an administrator account.

Usage (from the backend folder):
    python -m scripts.create_admin admin@example.com
The password is asked for and never shown.
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import auth  # noqa: E402
from app.database import init_db  # noqa: E402


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    init_db()
    password = getpass.getpass("Password (8+ characters): ")
    if password != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match.")
    user = auth.register(sys.argv[1], password, role="admin")
    print(f"Admin account {user.email} created.")


if __name__ == "__main__":
    main()

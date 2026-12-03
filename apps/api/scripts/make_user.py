"""Print one AUTH_USERS entry for an account.

    uv run python scripts/make_user.py alice "Alice Sharma"          # prompts for the password
    echo 'secret' | uv run python scripts/make_user.py alice "Alice Sharma" --password-stdin

Join several entries with ";" to build AUTH_USERS. Entries contain "$", so single-quote them
in a shell and paste them verbatim into the Render dashboard.
"""

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.auth import hash_password  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("username")
    parser.add_argument("display_name", nargs="?", help="Shown in the console and recorded on approvals")
    parser.add_argument("--password-stdin", action="store_true", help="Read the password from stdin")
    args = parser.parse_args()

    if ":" in args.username or ";" in args.username:
        parser.error("username must not contain ':' or ';'")
    display = (args.display_name or args.username).replace(";", ",")
    if args.password_stdin:
        password = sys.stdin.readline().rstrip("\r\n")
    else:
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Repeat password: "):
            parser.error("passwords do not match")
    if len(password) < 8:
        parser.error("password must be at least 8 characters")
    print(f"{args.username}:{hash_password(password)}:{display}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

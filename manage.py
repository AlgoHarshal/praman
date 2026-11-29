"""Small account-management commands for an existing PRAMAN database."""

import argparse
import os
import sys
from getpass import getpass
from pathlib import Path

from werkzeug.security import generate_password_hash

from config import Config
from services.db import connect


def main(argv=None):
    parser = argparse.ArgumentParser(description="Manage PRAMAN users")
    commands = parser.add_subparsers(dest="command", required=True)
    password_command = commands.add_parser("set-password", help="Change a user's password")
    password_command.add_argument("username")
    commands.add_parser("list-users", help="Show usernames and roles")
    args = parser.parse_args(argv)

    database = Path(os.getenv("DATABASE", Config.DATABASE))
    if not database.is_absolute():
        database = Path(__file__).resolve().parent / database
    if not database.is_file():
        print(f"Database not found: {database}", file=sys.stderr)
        return 1

    connection = connect(database)
    try:
        if args.command == "list-users":
            for username, role in connection.execute("SELECT username,role FROM users ORDER BY username"):
                print(f"{username} {role}")
            return 0

        user = connection.execute("SELECT 1 FROM users WHERE username=?", (args.username,)).fetchone()
        if user is None:
            print("User not found.", file=sys.stderr)
            return 1
        password = getpass("New password: ")
        confirmation = getpass("Confirm password: ")
        if password != confirmation:
            print("Passwords do not match.", file=sys.stderr)
            return 1
        if len(password) < 10:
            print("Password must be at least 10 characters.", file=sys.stderr)
            return 1
        connection.execute("UPDATE users SET password_hash=? WHERE username=?",
                           (generate_password_hash(password), args.username))
        connection.commit()
        print("OK")
        return 0
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())

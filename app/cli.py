"""Admin commands.  Usage: python -m app.cli create-user <username> [--password PW]"""

import argparse
import getpass
import sys

from sqlalchemy import select

from app.db import SessionLocal
from app.models import User
from app.security import hash_password


def create_user(username: str, password: str) -> None:
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.username == username)):
            sys.exit(f"User '{username}' already exists")
        db.add(User(username=username, password_hash=hash_password(password)))
        db.commit()
    print(f"Created user '{username}'")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    cu = sub.add_parser("create-user", help="create a login")
    cu.add_argument("username")
    cu.add_argument("--password", help="omit to be prompted")
    args = parser.parse_args(argv)

    if args.command == "create-user":
        password = args.password or getpass.getpass("Password: ")
        if len(password) < 6:
            sys.exit("Password must be at least 6 characters")
        create_user(args.username, password)


if __name__ == "__main__":
    main()

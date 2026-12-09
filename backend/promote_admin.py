"""Offline operator command. Requires trusted database access."""
import argparse
import os
from sqlalchemy import select
from sqlalchemy.orm import Session
from db import User, get_engine

def main():
    parser = argparse.ArgumentParser(description="Set administrator role for an existing account")
    parser.add_argument("email")
    parser.add_argument("--revoke", action="store_true")
    args = parser.parse_args()
    with Session(get_engine(os.environ["DATABASE_URL"])) as db:
        user = db.scalar(select(User).where(User.email == args.email.strip().lower()))
        if user is None:
            parser.error("Account not found")
        user.is_admin = not args.revoke
        db.commit()
        print("Administrator role updated")

if __name__ == "__main__":
    main()

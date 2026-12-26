"""
Create or reset the admin user.
Usage: python scripts/create_admin.py --email you@example.com      (asks for the password)
"""
import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.api.auth import hash_password
from app.database import SessionLocal, init_db
from app.models.db_models import AdminUser
from app.utils.logger import get_logger

log = get_logger("create_admin")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", default="admin@example.com")
    parser.add_argument("--name", default="Admin")
    args = parser.parse_args()
    password = getpass.getpass("New password (at least 10 characters): ")      # not in the shell history
    if len(password) < 10:
        sys.exit("Too short.")

    init_db()
    db = SessionLocal()
    try:
        user = db.query(AdminUser).filter_by(email=args.email).first()
        if user:
            user.password_hash = hash_password(password)
            user.full_name = args.name
            db.commit()
            log.info("Updated admin user: %s", args.email)
        else:
            user = AdminUser(
                email=args.email,
                password_hash=hash_password(password),
                full_name=args.name,
                role="admin",
            )
            db.add(user)
            db.commit()
            log.info("Created admin user: %s", args.email)
    finally:
        db.close()


if __name__ == "__main__":
    main()

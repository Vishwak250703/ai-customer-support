"""
Create or reset the admin user.
Usage: python scripts/create_admin.py --email admin@example.com --password secret123
"""
import sys, os, argparse
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import SessionLocal, init_db
from app.models.db_models import AdminUser
from app.api.auth import hash_password
from app.utils.logger import get_logger

log = get_logger("create_admin")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", default="admin@example.com")
    parser.add_argument("--password", default="admin123")
    parser.add_argument("--name", default="Admin")
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    try:
        user = db.query(AdminUser).filter_by(email=args.email).first()
        if user:
            user.password_hash = hash_password(args.password)
            user.full_name = args.name
            db.commit()
            log.info("Updated admin user: %s", args.email)
        else:
            user = AdminUser(
                email=args.email,
                password_hash=hash_password(args.password),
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

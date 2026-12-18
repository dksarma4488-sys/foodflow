"""Create an administrator account interactively in the configured backend.

Use this once with DATA_BACKEND=aws after provisioning the tables. Password input
is hidden and is never written to shell history or printed by the utility.
"""
import getpass
import re
import uuid
from datetime import datetime, timezone

from werkzeug.security import generate_password_hash

from app import create_app
from services.dynamodb_service import get_repository


def main():
    email = input("Administrator email: ").strip().lower()
    name = " ".join(input("Administrator name: ").strip().split())[:80]
    phone = " ".join(input("Administrator phone: ").strip().split())[:30]
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(name) < 2 or len(phone) < 7:
        raise SystemExit("A valid email, name, and phone number are required.")
    password = getpass.getpass("New password (at least 12 characters): ")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm or len(password) < 12 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise SystemExit("Passwords must match and contain at least 12 characters with a letter and a number.")
    app = create_app()
    with app.app_context():
        repo = get_repository()
        if repo.get_user_by_email(email):
            raise SystemExit("That email already exists. Use a separate administrative account.")
        user = {"user_id": uuid.uuid4().hex, "name": name, "email": email, "phone": phone,
                "password_hash": generate_password_hash(password), "address": "Administrator account",
                "role": "admin", "is_active": True, "created_at": datetime.now(timezone.utc).isoformat()}
        repo.save_user(user)
    print("Administrator created. Sign in at /login, then store this account's recovery path securely.")


if __name__ == "__main__":
    main()

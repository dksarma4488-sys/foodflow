"""Seed the sample users, restaurants, menu items and orders into the selected backend.

Only run this in a disposable demo account: seeded logins are intentionally public.
For AWS, set DATA_BACKEND=aws and run with a provisioning identity or a tightly
scoped temporary role. The EC2 runtime policy itself does not grant table creation.
"""
import os

os.environ.setdefault("DATA_BACKEND", "aws")

from app import create_app
from services.dynamodb_service import DuplicateOrder, _seed_data, get_repository


def main():
    app = create_app()
    with app.app_context():
        repo = get_repository()
        seed = _seed_data()
        for user in seed["users"]:
            if not repo.get_user_by_email(user["email"]):
                repo.save_user(user)
        for restaurant in seed["restaurants"]:
            repo.save_restaurant(restaurant)
        for item in seed["menu_items"]:
            repo.save_menu_item(item)
        for order in seed["orders"]:
            try:
                repo.create_order(order)
            except DuplicateOrder:
                pass
        print("Demo catalog loaded. Customer password: Demo123! Admin password: Admin123!")
        print("Remove the public demo accounts before any real deployment.")


if __name__ == "__main__":
    main()

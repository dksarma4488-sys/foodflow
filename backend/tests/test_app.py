"""Behavior-oriented Flask route and repository tests."""
from concurrent.futures import ThreadPoolExecutor
import json
import re

import pytest
from werkzeug.security import check_password_hash

from app import create_app
from services.dynamodb_service import DynamoRepository, DuplicateOrder, get_repository


@pytest.fixture()
def app(tmp_path):
    application = create_app({
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
        "SECRET_KEY": "test-only-secret-key",
        "DATA_BACKEND": "mock",
        "SIMULATE_ORDER_PROGRESS": True,
    })
    application.instance_path = str(tmp_path / "instance")
    yield application


@pytest.fixture()
def client(app):
    return app.test_client()


def sign_in(client, email="alex@example.com", password="Demo123!"):
    return client.post("/login", data={"email": email, "password": password}, follow_redirects=False)


def test_seed_data_and_homepage(client, app):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Good food" in response.data
    health = client.get("/healthz")
    assert health.status_code == 200
    assert health.json == {"status": "ok"}
    with app.app_context():
        repo = get_repository()
        assert len(repo.list_restaurants()) == 5
        assert len(repo.list_menu_items()) == 20
        assert len([u for u in repo.list_users() if u["role"] == "customer"]) == 3
        assert len(repo.list_orders()) >= 2


def test_register_hashes_password_and_duplicate_email_is_rejected(client, app):
    response = client.post("/register", data={
        "name": "Sam Rivera", "email": "sam@example.com", "phone": "+1 555 010 9911",
        "address": "8 North Street, Brooklyn", "password": "Supper2026",
    })
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")
    with app.app_context():
        user = get_repository().get_user_by_email("sam@example.com")
        assert user and user["password_hash"] != "Supper2026"
        assert check_password_hash(user["password_hash"], "Supper2026")
    client.post("/logout")
    duplicate = client.post("/register", data={
        "name": "Sam Rivera", "email": "sam@example.com", "phone": "+1 555 010 9911",
        "address": "8 North Street, Brooklyn", "password": "Supper2026",
    }, follow_redirects=True)
    assert b"already exists" in duplicate.data


def test_login_rejects_invalid_credentials_and_accepts_demo_customer(client):
    bad = sign_in(client, password="wrong-password")
    assert bad.status_code == 200
    assert b"incorrect" in bad.data
    good = sign_in(client)
    assert good.status_code == 302
    assert good.headers["Location"].endswith("/")
    assert client.get("/account").status_code == 200


def test_restaurant_search_and_menu_render(client):
    listing = client.get("/restaurants?q=biryani")
    assert listing.status_code == 200
    assert b"Saffron &amp; Stone" in listing.data or b"Saffron & Stone" in listing.data
    menu = client.get("/restaurants/rest_saffron?q=biryani")
    assert menu.status_code == 200
    assert b"Saffron chicken biryani" in menu.data
    assert b"Black dal makhani" not in menu.data


def test_cart_checkout_persists_server_priced_order_and_is_idempotent(client, app):
    sign_in(client)
    add = client.post("/cart/add/item_biryani", data={"quantity": "2"}, follow_redirects=True)
    assert b"added to your basket" in add.data
    checkout = client.get("/checkout")
    assert checkout.status_code == 200
    match = re.search(rb'name="idempotency_key" value="([A-Za-z0-9_-]+)"', checkout.data)
    assert match, "checkout should provide a signed-form idempotency token"
    token = match.group(1).decode()
    response = client.post("/checkout", data={"delivery_address": "24 Maple Avenue, Brooklyn, NY", "idempotency_key": token})
    assert response.status_code == 302
    assert "/orders/" in response.headers["Location"]
    order_id = response.headers["Location"].rsplit("/", 1)[1]
    detail = client.get(f"/orders/{order_id}")
    assert detail.status_code == 200
    assert b"Saffron chicken biryani" in detail.data
    assert b"not live courier GPS" in detail.data
    with app.app_context():
        repo = get_repository()
        order = repo.get_order(order_id)
        assert order is not None
        assert order["items"][0]["quantity"] == 2
        assert order["subtotal"] == 33.0
        assert order["delivery_fee"] == 0.0
        assert len([x for x in repo.list_orders(user_id="user_demo") if x["order_id"] == order_id]) == 1
        with pytest.raises(DuplicateOrder):
            repo.create_order(order)


def test_admin_pages_require_role_and_can_advance_orders(client, app):
    assert client.get("/admin").status_code == 302
    sign_in(client)
    assert client.get("/admin").status_code == 403
    client.post("/logout")
    sign_in(client, "admin@example.com", "Admin123!")
    assert client.get("/admin").status_code == 200
    assert client.get("/admin/customers").status_code == 200
    assert client.get("/admin/restaurants").status_code == 200
    assert client.get("/admin/restaurants/rest_saffron/edit").status_code == 200
    assert client.get("/admin/menu").status_code == 200
    assert client.get("/admin/menu/new").status_code == 200
    assert client.get("/admin/menu/item_biryani/edit").status_code == 200
    assert client.get("/admin/orders").status_code == 200
    response = client.post("/admin/orders/order_demo_kitchen/status", data={"order_status": "Out for Delivery"})
    assert response.status_code == 302
    with app.app_context():
        updated_order = get_repository().get_order("order_demo_kitchen")
        assert updated_order is not None
        assert updated_order["order_status"] == "Out for Delivery"


def test_order_status_is_private_and_manifest_is_served(client):
    sign_in(client, "taylor@example.com")
    denied = client.get("/orders/order_demo_delivered/status.json")
    assert denied.status_code == 403
    manifest = client.get("/manus-routes.json")
    assert manifest.status_code == 200
    assert manifest.is_json
    assert any(route["path"] == "/restaurants/<restaurant_id>" for route in manifest.json["routes"])
    assert any(route["path"] == "/admin/menu/<item_id>/edit" for route in manifest.json["routes"])


def test_admin_can_manage_restaurants_menu_and_customers(client, app):
    sign_in(client, "admin@example.com", "Admin123!")
    created_restaurant = client.post("/admin/restaurants", data={
        "restaurant_name": "Northside Table", "cuisine": "Seasonal bowls",
        "address": "25 Cedar Avenue", "rating": "4.6", "delivery_time": "20–30 min",
        "description": "Bright seasonal dishes made fresh.",
    })
    assert created_restaurant.status_code == 302
    with app.app_context():
        repo = get_repository()
        restaurant = next(r for r in repo.list_restaurants(active_only=False) if r["restaurant_name"] == "Northside Table")
        restaurant_id = restaurant["restaurant_id"]

    created_item = client.post("/admin/menu/new", data={
        "restaurant_id": restaurant_id, "item_name": "Cedar harvest bowl", "category": "Bowls",
        "description": "Roasted seasonal vegetables with grains and herbs.", "price": "12.25",
        "availability": "on",
    })
    assert created_item.status_code == 302
    with app.app_context():
        item = next(i for i in get_repository().list_menu_items() if i["item_name"] == "Cedar harvest bowl")
        item_id = item["item_id"]

    edit = client.post(f"/admin/menu/{item_id}/edit", data={
        "restaurant_id": restaurant_id, "item_name": "Cedar grain bowl", "category": "Bowls",
        "description": "Roasted seasonal vegetables with grains and fresh herbs.", "price": "12.75",
        "availability": "on",
    })
    assert edit.status_code == 302
    with app.app_context():
        updated_item = get_repository().get_menu_item(item_id)
        assert updated_item is not None
        assert updated_item["item_name"] == "Cedar grain bowl"

    assert client.post(f"/admin/menu/{item_id}/delete").status_code == 302
    assert client.post(f"/admin/restaurants/{restaurant_id}/toggle").status_code == 302
    assert client.post("/admin/customers/user_taylor/toggle").status_code == 302
    with app.app_context():
        repo = get_repository()
        assert repo.get_menu_item(item_id) is None
        updated_restaurant = repo.get_restaurant(restaurant_id)
        updated_customer = repo.get_user("user_taylor")
        assert updated_restaurant is not None
        assert updated_customer is not None
        assert updated_restaurant["is_active"] is False
        assert updated_customer["is_active"] is False


def test_checkout_requires_login_and_profile_validation(client):
    response = client.get("/checkout")
    assert response.status_code == 302
    sign_in(client)
    invalid = client.post("/account", data={"name": "A", "phone": "1", "address": "x"}, follow_redirects=True)
    assert b"Please check your name" in invalid.data


def test_mock_order_creation_is_atomic_for_concurrent_duplicate_ids(app):
    with app.app_context():
        repo = get_repository()
        order = {"order_id": "order_concurrent_idempotency_test"}

        def create_once(_):
            try:
                repo.create_order(order)
                return "created"
            except DuplicateOrder:
                return "duplicate"

        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(create_once, range(8)))

        assert outcomes.count("created") == 1
        assert outcomes.count("duplicate") == 7
        assert len([row for row in repo.list_orders() if row["order_id"] == order["order_id"]]) == 1


def test_sns_failure_is_best_effort_and_event_omits_customer_details(app, monkeypatch):
    import boto3
    from services.sns_service import publish_order_event

    class FailingSNSClient:
        calls = []

        def publish(self, **kwargs):
            self.calls.append(kwargs)
            raise RuntimeError("SNS unavailable in this test")

    sns_client = FailingSNSClient()
    monkeypatch.setattr(boto3, "client", lambda *_args, **_kwargs: sns_client)
    with app.app_context():
        app.config.update(DATA_BACKEND="aws", AWS_REGION="us-east-1",
                          AWS_ENDPOINT_URL=None, SNS_TOPIC_ARN="arn:aws:sns:us-east-1:123456789012:FoodDeliveryNotifications")
        result = publish_order_event({
            "order_id": "order_privacy_test",
            "order_status": "Order Placed",
            "restaurant_name": "Sample Kitchen",
            "created_at": "2026-12-14T00:00:00+00:00",
            "customer_email": "private@example.com",
            "delivery_address": "Private address",
            "items": [{"name": "Private basket item"}],
        }, "order_placed")

    assert result == {"sent": False, "mode": "aws", "reason": "publish_failed"}
    event = json.loads(sns_client.calls[0]["Message"])
    assert event["order_id"] == "order_privacy_test"
    assert "customer_email" not in event
    assert "delivery_address" not in event
    assert "items" not in event


def test_dynamodb_query_fetches_every_page():
    class PagedTable:
        def __init__(self):
            self.calls = []

        def query(self, **kwargs):
            self.calls.append(kwargs)
            page = len(self.calls)
            response: dict[str, object] = {"Items": [{"id": page}]}
            if page < 3:
                response["LastEvaluatedKey"] = {"id": page}
            return response

    table = PagedTable()
    rows = DynamoRepository._query_all(table, IndexName="demo-index")
    assert rows == [{"id": 1}, {"id": 2}, {"id": 3}]
    assert table.calls[1]["ExclusiveStartKey"] == {"id": 1}
    assert table.calls[2]["ExclusiveStartKey"] == {"id": 2}


@pytest.mark.parametrize("secret_key", ["", "short", "dev-only-change-me"])
def test_production_rejects_weak_session_secrets(secret_key):
    with pytest.raises(RuntimeError, match="at least 32 characters"):
        create_app({"APP_ENV": "production", "SECRET_KEY": secret_key})


def test_csrf_protection_rejects_post_without_token(tmp_path):
    application = create_app({
        "TESTING": True,
        "WTF_CSRF_ENABLED": True,
        "SECRET_KEY": "test-only-secret-key",
        "DATA_BACKEND": "mock",
    })
    application.instance_path = str(tmp_path / "csrf-instance")
    response = application.test_client().post("/login", data={"email": "alex@example.com", "password": "Demo123!"})
    assert response.status_code == 400

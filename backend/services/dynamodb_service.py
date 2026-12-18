"""Persistence adapters for local mock mode and AWS DynamoDB mode.

Mock data lives in instance/food_delivery.json and is intended for demonstrations.
The AWS adapter uses the EC2 instance profile through Boto3's default credential
chain; access keys are never read from application source.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import logging
import os
from pathlib import Path
import threading
import uuid
from typing import Any

from flask import current_app
from werkzeug.security import generate_password_hash

logger = logging.getLogger(__name__)

ORDER_STAGES = ["Order Placed", "Order Confirmed", "Preparing", "Out for Delivery", "Delivered"]
CATEGORIES = ["Bowls", "Pizza", "Burgers", "Indian", "Desserts"]


class DuplicateOrder(Exception):
    """Raised when an idempotency-derived order id was already persisted."""

    def __init__(self, existing_order=None):
        super().__init__("This checkout was already submitted.")
        self.existing_order = existing_order


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def _seed_data():
    now = datetime.now(timezone.utc)
    restaurants = [
        {"restaurant_id": "rest_saffron", "restaurant_name": "Saffron & Stone", "cuisine": "Modern Indian", "address": "18 Market Street", "rating": 4.9, "delivery_time": "20–30 min", "image_url": "/static/images/biryani.jpg", "is_active": True, "description": "Bright, spice-forward classics made for sharing."},
        {"restaurant_id": "rest_olio", "restaurant_name": "Olio House", "cuisine": "Italian", "address": "42 Garden Lane", "rating": 4.8, "delivery_time": "25–35 min", "image_url": "/static/images/food-table.jpg", "is_active": True, "description": "Wood-fired comfort with a little neighbourhood polish."},
        {"restaurant_id": "rest_goodgrain", "restaurant_name": "Good Grain", "cuisine": "Healthy bowls", "address": "7 Orchard Road", "rating": 4.7, "delivery_time": "15–25 min", "image_url": "/static/images/takeout.jpg", "is_active": True, "description": "Colourful bowls, crisp greens, and satisfying grains."},
        {"restaurant_id": "rest_goldenbun", "restaurant_name": "The Golden Bun", "cuisine": "Burgers", "address": "103 North Avenue", "rating": 4.6, "delivery_time": "20–30 min", "image_url": "/static/images/feast.jpg", "is_active": True, "description": "Smash burgers, hand-cut fries, no shortcuts."},
        {"restaurant_id": "rest_sugar", "restaurant_name": "Sugar House", "cuisine": "Bakery & desserts", "address": "5 Rose Street", "rating": 4.9, "delivery_time": "15–20 min", "image_url": "/static/images/food-table.jpg", "is_active": True, "description": "Small-batch bakes and joyful after-dinner treats."},
    ]
    raw_items = [
        ("item_biryani", "Saffron chicken biryani", "Indian", "Layered basmati, slow-cooked chicken, saffron, and cool raita.", 16.50, "rest_saffron", "/static/images/biryani.jpg"),
        ("item_paneer", "Tandoori paneer tikka", "Indian", "Charred paneer, peppers, mint chutney, and lemon.", 13.00, "rest_saffron", "/static/images/food-table.jpg"),
        ("item_dal", "Black dal makhani", "Indian", "Overnight-simmered lentils finished with cream and spice.", 11.50, "rest_saffron", "/static/images/biryani.jpg"),
        ("item_naan", "Garlic butter naan", "Indian", "Tandoor-baked naan brushed with garlic butter.", 4.50, "rest_saffron", "/static/images/takeout.jpg"),
        ("item_gulab", "Warm gulab jamun", "Desserts", "Cardamom syrup, pistachio, and a little vanilla cream.", 6.00, "rest_saffron", "/static/images/feast.jpg"),
        ("item_margherita", "Margherita pizza", "Pizza", "San Marzano tomato, fior di latte, basil.", 15.00, "rest_olio", "/static/images/food-table.jpg"),
        ("item_pepperoni", "Hot honey pepperoni", "Pizza", "Pepperoni, mozzarella, and house hot honey.", 18.50, "rest_olio", "/static/images/feast.jpg"),
        ("item_mushroom", "Wild mushroom tagliatelle", "Pizza", "Fresh pasta, forest mushrooms, parmesan, thyme.", 19.00, "rest_olio", "/static/images/takeout.jpg"),
        ("item_arancini", "Crispy arancini", "Pizza", "Golden risotto bites with tomato sugo.", 9.00, "rest_olio", "/static/images/food-table.jpg"),
        ("item_tiramisu", "House tiramisu", "Desserts", "Espresso-soaked layers and cocoa.", 8.50, "rest_olio", "/static/images/feast.jpg"),
        ("item_green", "Green goddess bowl", "Bowls", "Avocado, quinoa, crunchy greens, and herby dressing.", 14.50, "rest_goodgrain", "/static/images/takeout.jpg"),
        ("item_salmon", "Citrus salmon bowl", "Bowls", "Roasted salmon, brown rice, cucumber, orange ponzu.", 18.00, "rest_goodgrain", "/static/images/food-table.jpg"),
        ("item_falafel", "Crispy falafel bowl", "Bowls", "Herb falafel, hummus, pickled cabbage, warm pita.", 14.00, "rest_goodgrain", "/static/images/biryani.jpg"),
        ("item_sweetpotato", "Miso sweet potato", "Bowls", "Roasted sweet potato, sesame, greens, ginger tahini.", 12.50, "rest_goodgrain", "/static/images/takeout.jpg"),
        ("item_oatbar", "Almond oat cookie", "Desserts", "Chewy, buttery, baked fresh each morning.", 4.00, "rest_goodgrain", "/static/images/feast.jpg"),
        ("item_classic", "Classic smash burger", "Burgers", "Two crisp-edged patties, American cheese, house sauce.", 15.50, "rest_goldenbun", "/static/images/feast.jpg"),
        ("item_mushburger", "Mushroom Swiss burger", "Burgers", "Sautéed mushrooms, Swiss, garlic aioli.", 17.00, "rest_goldenbun", "/static/images/takeout.jpg"),
        ("item_fries", "Rosemary shoestring fries", "Burgers", "Crisp fries with rosemary salt and smoked ketchup.", 6.50, "rest_goldenbun", "/static/images/food-table.jpg"),
        ("item_chicken", "Crispy chicken sandwich", "Burgers", "Buttermilk chicken, pickles, slaw, chilli honey.", 16.00, "rest_goldenbun", "/static/images/feast.jpg"),
        ("item_brownie", "Salted fudge brownie", "Desserts", "Dark chocolate, toasted walnut, flaky sea salt.", 7.00, "rest_sugar", "/static/images/biryani.jpg"),
    ]
    items = [{"item_id": iid, "item_name": name, "category": category, "description": desc, "price": price, "restaurant_id": rid, "image_url": image, "availability": True} for iid, name, category, desc, price, rid, image in raw_items]
    users = [
        {"user_id": "user_demo", "name": "Alex Morgan", "email": "alex@example.com", "phone": "+1 555 010 2040", "password_hash": generate_password_hash("Demo123!"), "address": "24 Maple Avenue, Brooklyn, NY", "role": "customer", "is_active": True, "created_at": (now - timedelta(days=20)).isoformat()},
        {"user_id": "user_taylor", "name": "Taylor Chen", "email": "taylor@example.com", "phone": "+1 555 010 2041", "password_hash": generate_password_hash("Demo123!"), "address": "18 Willow Lane, Brooklyn, NY", "role": "customer", "is_active": True, "created_at": (now - timedelta(days=12)).isoformat()},
        {"user_id": "user_jordan", "name": "Jordan Lee", "email": "jordan@example.com", "phone": "+1 555 010 2042", "password_hash": generate_password_hash("Demo123!"), "address": "5 Park Place, Brooklyn, NY", "role": "customer", "is_active": True, "created_at": (now - timedelta(days=8)).isoformat()},
        {"user_id": "user_admin", "name": "Demo Administrator", "email": "admin@example.com", "phone": "+1 555 010 2000", "password_hash": generate_password_hash("Admin123!"), "address": "Market Street Office", "role": "admin", "is_active": True, "created_at": (now - timedelta(days=40)).isoformat()},
    ]
    orders = [
        {"order_id": "order_demo_delivered", "user_id": "user_demo", "customer_name": "Alex Morgan", "restaurant_id": "rest_saffron", "restaurant_name": "Saffron & Stone",
         "items": [{"item_id": "item_biryani", "name": "Saffron chicken biryani", "price": 16.50, "quantity": 1}, {"item_id": "item_naan", "name": "Garlic butter naan", "price": 4.50, "quantity": 1}],
         "subtotal": 21.00, "delivery_fee": 2.99, "total_amount": 23.99, "delivery_address": "24 Maple Avenue, Brooklyn, NY", "order_status": "Delivered",
         "status_history": [{"status": "Order Placed", "at": (now - timedelta(hours=3)).isoformat()}, {"status": "Delivered", "at": (now - timedelta(hours=2, minutes=40)).isoformat()}],
         "created_at": (now - timedelta(hours=3)).isoformat(), "updated_at": (now - timedelta(hours=2, minutes=40)).isoformat(), "idempotency_key": "seed-demo-order", "payment_mode": "Pay on delivery (demo)"},
        {"order_id": "order_demo_kitchen", "user_id": "user_taylor", "customer_name": "Taylor Chen", "restaurant_id": "rest_olio", "restaurant_name": "Olio House",
         "items": [{"item_id": "item_margherita", "name": "Margherita pizza", "price": 15.00, "quantity": 1}, {"item_id": "item_tiramisu", "name": "House tiramisu", "price": 8.50, "quantity": 1}],
         "subtotal": 23.50, "delivery_fee": 2.99, "total_amount": 26.49, "delivery_address": "18 Willow Lane, Brooklyn, NY", "order_status": "Preparing",
         "status_history": [{"status": "Order Placed", "at": (now - timedelta(minutes=8)).isoformat()}, {"status": "Order Confirmed", "at": (now - timedelta(minutes=7)).isoformat()}, {"status": "Preparing", "at": (now - timedelta(minutes=6)).isoformat()}],
         "created_at": (now - timedelta(minutes=8)).isoformat(), "updated_at": (now - timedelta(minutes=6)).isoformat(), "idempotency_key": "seed-taylor-order", "payment_mode": "Pay on delivery (demo)"},
        {"order_id": "order_demo_rider", "user_id": "user_jordan", "customer_name": "Jordan Lee", "restaurant_id": "rest_goldenbun", "restaurant_name": "The Golden Bun",
         "items": [{"item_id": "item_classic", "name": "Classic smash burger", "price": 15.50, "quantity": 1}, {"item_id": "item_fries", "name": "Rosemary shoestring fries", "price": 6.50, "quantity": 1}],
         "subtotal": 22.00, "delivery_fee": 2.99, "total_amount": 24.99, "delivery_address": "5 Park Place, Brooklyn, NY", "order_status": "Out for Delivery",
         "status_history": [{"status": "Order Placed", "at": (now - timedelta(minutes=35)).isoformat()}, {"status": "Order Confirmed", "at": (now - timedelta(minutes=34)).isoformat()}, {"status": "Preparing", "at": (now - timedelta(minutes=28)).isoformat()}, {"status": "Out for Delivery", "at": (now - timedelta(minutes=12)).isoformat()}],
         "created_at": (now - timedelta(minutes=35)).isoformat(), "updated_at": (now - timedelta(minutes=12)).isoformat(), "idempotency_key": "seed-jordan-order", "payment_mode": "Pay on delivery (demo)"},
    ]
    return {"users": users, "restaurants": restaurants, "menu_items": items, "orders": orders}


class MockRepository:
    def __init__(self, data_path: str):
        self.path = Path(data_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        if not self.path.exists():
            self._write(_seed_data())

    def _read(self):
        with self._lock:
            try:
                return json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                logger.exception("Could not read local demo data")
                raise RuntimeError("Local demo data could not be read. Check the instance/ directory.")

    def _write(self, data):
        with self._lock:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)

    def _mutate(self, action):
        with self._lock:
            data = self._read()
            result = action(data)
            self._write(data)
            return result

    def get_user_by_email(self, email):
        email = email.strip().lower()
        return next((u for u in self._read()["users"] if u["email"].lower() == email), None)

    def get_user(self, user_id):
        return next((u for u in self._read()["users"] if u["user_id"] == user_id), None)

    def list_users(self):
        return sorted(self._read()["users"], key=lambda u: u.get("created_at", ""), reverse=True)

    def save_user(self, user):
        def action(data):
            for i, old in enumerate(data["users"]):
                if old["user_id"] == user["user_id"]:
                    data["users"][i] = dict(user)
                    return
            data["users"].append(dict(user))
        self._mutate(action)
        return user

    def list_restaurants(self, active_only=True):
        rows = self._read()["restaurants"]
        return sorted([r for r in rows if not active_only or r.get("is_active", True)], key=lambda r: r["restaurant_name"])

    def get_restaurant(self, restaurant_id):
        return next((r for r in self._read()["restaurants"] if r["restaurant_id"] == restaurant_id), None)

    def save_restaurant(self, restaurant):
        def action(data):
            for i, old in enumerate(data["restaurants"]):
                if old["restaurant_id"] == restaurant["restaurant_id"]:
                    data["restaurants"][i] = dict(restaurant)
                    return
            data["restaurants"].append(dict(restaurant))
        self._mutate(action)
        return restaurant

    def list_menu_items(self, restaurant_id=None, query="", category=None, available_only=False):
        rows = self._read()["menu_items"]
        term = (query or "").strip().lower()
        return [i for i in rows if (not restaurant_id or i["restaurant_id"] == restaurant_id)
                and (not available_only or i.get("availability", True))
                and (not category or i.get("category") == category)
                and (not term or term in i["item_name"].lower() or term in i["description"].lower() or term in i.get("category", "").lower())]

    def get_menu_item(self, item_id):
        return next((i for i in self._read()["menu_items"] if i["item_id"] == item_id), None)

    def save_menu_item(self, item):
        def action(data):
            for i, old in enumerate(data["menu_items"]):
                if old["item_id"] == item["item_id"]:
                    data["menu_items"][i] = dict(item)
                    return
            data["menu_items"].append(dict(item))
        self._mutate(action)
        return item

    def delete_menu_item(self, item_id):
        self._mutate(lambda data: data.update(menu_items=[i for i in data["menu_items"] if i["item_id"] != item_id]))

    def list_orders(self, user_id=None, restaurant_id=None):
        rows = self._read()["orders"]
        if user_id:
            rows = [o for o in rows if o.get("user_id") == user_id]
        if restaurant_id:
            rows = [o for o in rows if o.get("restaurant_id") == restaurant_id]
        return sorted(rows, key=lambda o: o.get("created_at", ""), reverse=True)

    def get_order(self, order_id):
        return next((o for o in self._read()["orders"] if o["order_id"] == order_id), None)

    def create_order(self, order):
        duplicate = None

        def action(data):
            nonlocal duplicate
            duplicate = next((row for row in data["orders"] if row["order_id"] == order["order_id"]), None)
            if duplicate is None:
                data["orders"].append(dict(order))

        self._mutate(action)
        if duplicate:
            raise DuplicateOrder(duplicate)
        return order

    def update_order_status(self, order_id, status, expected_status=None):
        updated = None
        def action(data):
            nonlocal updated
            for order in data["orders"]:
                if order["order_id"] == order_id:
                    if expected_status and order["order_status"] != expected_status:
                        return
                    order["order_status"] = status
                    order["updated_at"] = utc_now()
                    order.setdefault("status_history", []).append({"status": status, "at": order["updated_at"]})
                    updated = dict(order)
                    return
        self._mutate(action)
        return updated


class DynamoRepository:
    def __init__(self, config):
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError("AWS mode requires boto3. Install the requirements before setting DATA_BACKEND=aws.") from exc
        kwargs = {"region_name": config["AWS_REGION"]}
        if config.get("AWS_ENDPOINT_URL"):
            kwargs["endpoint_url"] = config["AWS_ENDPOINT_URL"]
        # boto3's default credential chain uses the EC2 instance profile in production.
        self.db: Any = boto3.resource("dynamodb", **kwargs)
        self.users: Any = self.db.Table(config["USERS_TABLE"])
        self.restaurants: Any = self.db.Table(config["RESTAURANTS_TABLE"])
        self.menu: Any = self.db.Table(config["MENU_ITEMS_TABLE"])
        self.orders: Any = self.db.Table(config["ORDERS_TABLE"])

    @staticmethod
    def _native(value):
        if isinstance(value, Decimal):
            return int(value) if value == value.to_integral_value() else float(value)
        if isinstance(value, list):
            return [DynamoRepository._native(v) for v in value]
        if isinstance(value, dict):
            return {k: DynamoRepository._native(v) for k, v in value.items()}
        return value

    @staticmethod
    def _ddb(value):
        if isinstance(value, float):
            return Decimal(str(value))
        if isinstance(value, list):
            return [DynamoRepository._ddb(v) for v in value]
        if isinstance(value, dict):
            return {k: DynamoRepository._ddb(v) for k, v in value.items()}
        return value

    @staticmethod
    def _scan_all(table, **kwargs):
        result = []
        response = table.scan(**kwargs)
        result.extend(response.get("Items", []))
        while response.get("LastEvaluatedKey"):
            response = table.scan(ExclusiveStartKey=response["LastEvaluatedKey"], **kwargs)
            result.extend(response.get("Items", []))
        return result

    @staticmethod
    def _query_all(table, **kwargs):
        result = []
        response = table.query(**kwargs)
        result.extend(response.get("Items", []))
        while response.get("LastEvaluatedKey"):
            response = table.query(ExclusiveStartKey=response["LastEvaluatedKey"], **kwargs)
            result.extend(response.get("Items", []))
        return result

    def get_user_by_email(self, email):
        from boto3.dynamodb.conditions import Key
        response = self.users.query(IndexName="EmailIndex", KeyConditionExpression=Key("email").eq(email.strip().lower()), Limit=1)
        return self._native(response.get("Items", [None])[0])

    def get_user(self, user_id):
        row = self.users.get_item(Key={"user_id": user_id}).get("Item")
        return self._native(row) if row else None

    def list_users(self):
        return sorted((self._native(x) for x in self._scan_all(self.users)), key=lambda u: u.get("created_at", ""), reverse=True)

    def save_user(self, user):
        self.users.put_item(Item=self._ddb(user))
        return user

    def list_restaurants(self, active_only=True):
        rows = [self._native(x) for x in self._scan_all(self.restaurants)]
        return sorted([r for r in rows if not active_only or r.get("is_active", True)], key=lambda r: r["restaurant_name"])

    def get_restaurant(self, restaurant_id):
        row = self.restaurants.get_item(Key={"restaurant_id": restaurant_id}).get("Item")
        return self._native(row) if row else None

    def save_restaurant(self, restaurant):
        self.restaurants.put_item(Item=self._ddb(restaurant))
        return restaurant

    def list_menu_items(self, restaurant_id=None, query="", category=None, available_only=False):
        from boto3.dynamodb.conditions import Key
        if restaurant_id:
            rows = self._query_all(self.menu, IndexName="RestaurantIndex",
                                   KeyConditionExpression=Key("restaurant_id").eq(restaurant_id))
        else:
            rows = self._scan_all(self.menu)
        rows = [self._native(x) for x in rows]
        term = (query or "").strip().lower()
        return [i for i in rows if (not available_only or i.get("availability", True))
                and (not category or i.get("category") == category)
                and (not term or term in i["item_name"].lower() or term in i.get("description", "").lower() or term in i.get("category", "").lower())]

    def get_menu_item(self, item_id):
        row = self.menu.get_item(Key={"item_id": item_id}).get("Item")
        return self._native(row) if row else None

    def save_menu_item(self, item):
        self.menu.put_item(Item=self._ddb(item))
        return item

    def delete_menu_item(self, item_id):
        self.menu.delete_item(Key={"item_id": item_id})

    def list_orders(self, user_id=None, restaurant_id=None):
        from boto3.dynamodb.conditions import Key
        if user_id:
            rows = self._query_all(self.orders, IndexName="UserOrdersIndex",
                                   KeyConditionExpression=Key("user_id").eq(user_id), ScanIndexForward=False)
        elif restaurant_id:
            rows = self._query_all(self.orders, IndexName="RestaurantOrdersIndex",
                                   KeyConditionExpression=Key("restaurant_id").eq(restaurant_id), ScanIndexForward=False)
        else:
            rows = self._scan_all(self.orders)
        return sorted((self._native(x) for x in rows), key=lambda o: o.get("created_at", ""), reverse=True)

    def get_order(self, order_id):
        row = self.orders.get_item(Key={"order_id": order_id}).get("Item")
        return self._native(row) if row else None

    def create_order(self, order):
        from botocore.exceptions import ClientError
        try:
            self.orders.put_item(Item=self._ddb(order), ConditionExpression="attribute_not_exists(order_id)")
            return order
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                raise DuplicateOrder(self.get_order(order["order_id"])) from exc
            raise

    def update_order_status(self, order_id, status, expected_status=None):
        from botocore.exceptions import ClientError
        from boto3.dynamodb.conditions import Attr
        now = utc_now()
        history = {"status": status, "at": now}
        kwargs = {"Key": {"order_id": order_id},
                  "UpdateExpression": "SET #s = :new, updated_at = :now, status_history = list_append(if_not_exists(status_history, :empty), :history)",
                  "ExpressionAttributeNames": {"#s": "order_status"},
                  "ExpressionAttributeValues": {":new": status, ":now": now, ":empty": [], ":history": [history]},
                  "ReturnValues": "ALL_NEW"}
        if expected_status:
            kwargs["ConditionExpression"] = Attr("order_status").eq(expected_status)
        try:
            response = self.orders.update_item(**kwargs)
            return self._native(response.get("Attributes"))
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return None
            raise


def get_repository():
    repo = current_app.extensions.get("foodflow_repository")
    if repo is None:
        if current_app.config["DATA_BACKEND"] == "aws":
            repo = DynamoRepository(current_app.config)
        else:
            repo = MockRepository(str(Path(current_app.instance_path) / "food_delivery.json"))
        current_app.extensions["foodflow_repository"] = repo
    return repo

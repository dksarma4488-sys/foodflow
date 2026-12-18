"""Environment-based configuration for the food-delivery prototype."""
import os


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-me")
    APP_ENV = os.environ.get("APP_ENV", "development").lower()
    DATA_BACKEND = os.environ.get("DATA_BACKEND", "mock").lower()
    AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
    AWS_ENDPOINT_URL = os.environ.get("AWS_ENDPOINT_URL") or None
    SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN", "")
    SNS_TOPIC_NAME = os.environ.get("SNS_TOPIC_NAME", "FoodDeliveryNotifications")
    USERS_TABLE = os.environ.get("USERS_TABLE", "Users")
    RESTAURANTS_TABLE = os.environ.get("RESTAURANTS_TABLE", "Restaurants")
    MENU_ITEMS_TABLE = os.environ.get("MENU_ITEMS_TABLE", "MenuItems")
    ORDERS_TABLE = os.environ.get("ORDERS_TABLE", "Orders")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_NAME = "foodflow_session"
    SESSION_COOKIE_PATH = "/"
    SESSION_COOKIE_SAMESITE = os.environ.get(
        "SESSION_COOKIE_SAMESITE",
        "None" if APP_ENV in {"preview", "production"} else "Lax",
    )
    SESSION_COOKIE_SECURE = os.environ.get(
        "SESSION_COOKIE_SECURE",
        "true" if APP_ENV in {"preview", "production"} else "false",
    ).lower() == "true"
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 24 * 7
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024
    SIMULATE_ORDER_PROGRESS = os.environ.get("SIMULATE_ORDER_PROGRESS", "true").lower() == "true"
    DELIVERY_FEE = 2.99
    FREE_DELIVERY_THRESHOLD = 30.0
    TESTING = False

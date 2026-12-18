
"""FoodFlow Flask application entry point."""
from datetime import datetime
import os

from flask import Flask, jsonify, render_template
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config

csrf = CSRFProtect()


def create_app(test_config=None):
    app = Flask(
        __name__,
        instance_relative_config=True,
        template_folder="../frontend/templates",
        static_folder="../frontend/static",
    )

    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)

    secret_key = app.config.get("SECRET_KEY")

    if app.config["APP_ENV"] == "production" and (
        not isinstance(secret_key, str)
        or len(secret_key) < 32
        or secret_key == "dev-only-change-me"
    ):
        raise RuntimeError(
            "Set a random SECRET_KEY of at least 32 characters "
            "before production startup."
        )

    if app.config["APP_ENV"] in {"production", "preview"}:
        app.wsgi_app = ProxyFix(
            app.wsgi_app, x_for=1, x_proto=1, x_host=1
        )

    csrf.init_app(app)

    from services.dynamodb_service import get_repository

    @app.before_request
    def bind_current_user():
        from flask import g, session

        repo = get_repository()
        g.user = (
            repo.get_user(session.get("user_id"))
            if session.get("user_id")
            else None
        )

        if g.user and not g.user.get("is_active", True):
            session.clear()
            g.user = None

    @app.context_processor
    def template_globals():
        from flask import g, session

        cart = session.get("cart", {})

        return {
            "current_user": getattr(g, "user", None),
            "cart_count": sum(int(q) for q in cart.values()),
            "now_year": datetime.now().year,
        }

    @app.template_filter("currency")
    def currency(value):
        try:
            return f"${float(value):,.2f}"
        except (TypeError, ValueError):
            return "$0.00"

    from routes.auth import bp as auth_bp
    from routes.customer import bp as customer_bp
    from routes.orders import bp as orders_bp
    from routes.admin import bp as admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(customer_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(admin_bp)

    @app.get("/healthz")
    def healthcheck():
        return jsonify({"status": "ok"})

    @app.get("/manus-routes.json")
    def route_manifest():
        return jsonify({"routes": [
            {"path": "/", "title": "Home"},
            {"path": "/restaurants", "title": "Restaurants"},
            {"path": "/restaurants/<restaurant_id>", "title": "Restaurant menu"},
            {"path": "/login", "title": "Log in"},
            {"path": "/register", "title": "Create account"},
            {"path": "/account", "title": "Your profile"},
            {"path": "/cart", "title": "Your basket"},
            {"path": "/checkout", "title": "Checkout"},
            {"path": "/orders", "title": "Order history"},
            {"path": "/orders/<order_id>", "title": "Order tracking"},
            {"path": "/admin", "title": "Admin dashboard"},
            {"path": "/admin/customers", "title": "Manage customers"},
            {"path": "/admin/restaurants", "title": "Manage restaurants"},
            {"path": "/admin/restaurants/<restaurant_id>/edit", "title": "Edit restaurant"},
            {"path": "/admin/menu", "title": "Manage menu"},
            {"path": "/admin/menu/new", "title": "Add menu item"},
            {"path": "/admin/menu/<item_id>/edit", "title": "Edit menu item"},
            {"path": "/admin/orders", "title": "Manage orders"},
        ]})

    @app.errorhandler(400)
    def bad_request(_error):
        return render_template(
            "error.html",
            code=400,
            message="That request could not be verified. Refresh and try again."
        ), 400

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template(
            "error.html",
            code=403,
            message="You do not have permission to view that page."
        ), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template(
            "error.html",
            code=404,
            message="We couldn't find that page or item."
        ), 404

    @app.errorhandler(500)
    def server_error(_error):
        return render_template(
            "error.html",
            code=500,
            message="Something went wrong. Please try again in a moment."
        ), 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "3000")),
        debug=False
    )

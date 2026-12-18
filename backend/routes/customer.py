"""Restaurant browsing, menu, cart and checkout routes."""
import hashlib
import re
import secrets
from datetime import datetime, timezone

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for

from routes.security import login_required
from services.dynamodb_service import CATEGORIES, DuplicateOrder, get_repository
from services.sns_service import publish_order_event

bp = Blueprint("customer", __name__)


def cart_context(repo):
    cart = session.get("cart", {})
    lines = []
    subtotal = 0.0
    restaurant_id = None
    for item_id, raw_quantity in cart.items():
        item = repo.get_menu_item(item_id)
        if not item or not item.get("availability", True):
            continue
        quantity = max(1, min(20, int(raw_quantity)))
        restaurant_id = restaurant_id or item.get("restaurant_id")
        line_total = round(float(item["price"]) * quantity, 2)
        subtotal += line_total
        lines.append({"item": item, "quantity": quantity, "line_total": line_total})
    subtotal = round(subtotal, 2)
    fee = 0.0 if subtotal == 0 or subtotal >= float(current_app.config.get("FREE_DELIVERY_THRESHOLD", 30)) else float(current_app.config.get("DELIVERY_FEE", 2.99))
    restaurant = repo.get_restaurant(restaurant_id) if restaurant_id else None
    return {"lines": lines, "subtotal": subtotal, "delivery_fee": fee, "total": round(subtotal + fee, 2), "restaurant": restaurant}


def _safe_return(default):
    ref = request.referrer or ""
    if ref and not ref.startswith("//") and (not request.host or request.host in ref):
        from urllib.parse import urlsplit
        path = urlsplit(ref).path
        if path.startswith("/"):
            return path
    return default


@bp.get("/")
def index():
    repo = get_repository()
    restaurants = repo.list_restaurants()[:4]
    counts = {r["restaurant_id"]: len(repo.list_menu_items(restaurant_id=r["restaurant_id"], available_only=True)) for r in restaurants}
    return render_template("index.html", restaurants=restaurants, menu_counts=counts, categories=CATEGORIES)


@bp.get("/restaurants")
def restaurants():
    repo = get_repository()
    term = (request.args.get("q") or "").strip()[:80]
    category = (request.args.get("category") or "").strip()[:40]
    rows = repo.list_restaurants()
    result = []
    for restaurant in rows:
        menu = repo.list_menu_items(restaurant_id=restaurant["restaurant_id"], query=term, category=category or None, available_only=True)
        match = not term or term.lower() in restaurant["restaurant_name"].lower() or term.lower() in restaurant["cuisine"].lower() or bool(menu)
        if match and (not category or menu):
            restaurant = dict(restaurant)
            restaurant["menu_count"] = len(repo.list_menu_items(restaurant_id=restaurant["restaurant_id"], available_only=True))
            result.append(restaurant)
    return render_template("restaurants.html", restaurants=result, query=term, category=category, categories=CATEGORIES)


@bp.get("/restaurants/<restaurant_id>")
def menu(restaurant_id):
    repo = get_repository()
    restaurant = repo.get_restaurant(restaurant_id)
    if not restaurant or not restaurant.get("is_active", True):
        from flask import abort
        abort(404)
    query = (request.args.get("q") or "").strip()[:80]
    category = (request.args.get("category") or "").strip()[:40]
    items = repo.list_menu_items(restaurant_id=restaurant_id, query=query, category=category or None, available_only=True)
    return render_template("menu.html", restaurant=restaurant, items=items, query=query, category=category, categories=CATEGORIES)


@bp.get("/cart")
def cart():
    repo = get_repository()
    return render_template("cart.html", cart=cart_context(repo))


@bp.post("/cart/add/<item_id>")
def add_to_cart(item_id):
    repo = get_repository()
    item = repo.get_menu_item(item_id)
    if not item or not item.get("availability", True):
        flash("That menu item is not available right now.", "error")
        return redirect(_safe_return(url_for("customer.restaurants")))
    cart = session.get("cart", {})
    current_restaurant = next((repo.get_menu_item(key).get("restaurant_id") for key in cart if repo.get_menu_item(key)), None)
    if current_restaurant and current_restaurant != item["restaurant_id"]:
        cart = {}
        flash("We started a fresh basket for this restaurant.", "info")
    try:
        quantity = max(1, min(20, int(request.form.get("quantity", "1"))))
    except (TypeError, ValueError):
        quantity = 1
    cart[item_id] = min(20, int(cart.get(item_id, 0)) + quantity)
    session["cart"] = cart
    flash(f"{item['item_name']} added to your basket.", "success")
    return redirect(_safe_return(url_for("customer.cart")))


@bp.post("/cart/update/<item_id>")
def update_cart(item_id):
    cart = session.get("cart", {})
    if item_id not in cart:
        flash("That item is no longer in your basket.", "info")
        return redirect(url_for("customer.cart"))
    try:
        quantity = int(request.form.get("quantity", "1"))
    except (TypeError, ValueError):
        quantity = 0
    if quantity < 1:
        cart.pop(item_id, None)
    else:
        cart[item_id] = min(quantity, 20)
    session["cart"] = cart
    return redirect(url_for("customer.cart"))


@bp.post("/cart/remove/<item_id>")
def remove_from_cart(item_id):
    cart = session.get("cart", {})
    cart.pop(item_id, None)
    session["cart"] = cart
    flash("Item removed from your basket.", "info")
    return redirect(url_for("customer.cart"))


@bp.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    repo = get_repository()
    cart = cart_context(repo)
    if not cart["lines"] or not cart["restaurant"]:
        flash("Add something delicious before checkout.", "info")
        return redirect(url_for("customer.restaurants"))
    if request.method == "POST":
        address = " ".join((request.form.get("delivery_address") or "").strip().split())[:240]
        token = (request.form.get("idempotency_key") or "").strip()[:100]
        if len(address) < 8 or not re.fullmatch(r"[A-Za-z0-9_-]{16,100}", token):
            flash("Please check the delivery address and refresh checkout before placing your order.", "error")
            return redirect(url_for("customer.checkout"))
        # Re-read all catalog data on the server; never trust prices from the browser.
        restaurant = repo.get_restaurant(cart["restaurant"]["restaurant_id"])
        if not restaurant or not restaurant.get("is_active", True):
            flash("This restaurant is not taking orders right now.", "error")
            return redirect(url_for("customer.restaurants"))
        item_snapshots = []
        subtotal = 0.0
        for line in cart["lines"]:
            item = repo.get_menu_item(line["item"]["item_id"])
            if not item or not item.get("availability", True) or item.get("restaurant_id") != restaurant["restaurant_id"]:
                flash("A basket item is no longer available. Please review your basket.", "error")
                return redirect(url_for("customer.cart"))
            qty = line["quantity"]
            price = round(float(item["price"]), 2)
            subtotal += price * qty
            item_snapshots.append({"item_id": item["item_id"], "name": item["item_name"], "price": price, "quantity": qty})
        subtotal = round(subtotal, 2)
        fee = 0.0 if subtotal >= current_app_config("FREE_DELIVERY_THRESHOLD", 30) else current_app_config("DELIVERY_FEE", 2.99)
        order_id = hashlib.sha256(f"{g.user['user_id']}:{token}".encode()).hexdigest()[:32]
        created_at = datetime.now(timezone.utc).isoformat()
        order = {"order_id": order_id, "user_id": g.user["user_id"], "customer_name": g.user["name"],
                 "customer_email": g.user["email"], "restaurant_id": restaurant["restaurant_id"],
                 "restaurant_name": restaurant["restaurant_name"], "items": item_snapshots,
                 "subtotal": subtotal, "delivery_fee": fee, "total_amount": round(subtotal + fee, 2),
                 "delivery_address": address, "order_status": "Order Placed",
                 "status_history": [{"status": "Order Placed", "at": created_at}],
                 "created_at": created_at, "updated_at": created_at, "idempotency_key": token,
                 "payment_mode": "Pay on delivery (prototype)"}
        try:
            repo.create_order(order)
        except DuplicateOrder as duplicate:
            existing = duplicate.existing_order or repo.get_order(order_id)
            if existing and existing.get("user_id") == g.user["user_id"]:
                session.pop("cart", None)
                flash("That order was already received. Here is your receipt.", "info")
                return redirect(url_for("orders.detail", order_id=existing["order_id"]))
            flash("We could not confirm this submission. Please review your orders.", "error")
            return redirect(url_for("orders.history"))
        except Exception:
            from flask import current_app
            current_app.logger.exception("Order persistence failed")
            flash("We couldn't save your order. Your basket is unchanged; please try again.", "error")
            return redirect(url_for("customer.checkout"))
        # The order is already durable. Notification errors are best-effort and must not undo it.
        publish_order_event(order, "order_placed")
        session.pop("cart", None)
        flash("Order placed! Your kitchen updates will appear here. Tracking is simulated for this prototype.", "success")
        return redirect(url_for("orders.detail", order_id=order_id))
    import secrets
    token = secrets.token_urlsafe(24)
    return render_template("checkout.html", cart=cart, user=g.user, idempotency_key=token)


def current_app_config(key, default):
    from flask import current_app
    return current_app.config.get(key, default)

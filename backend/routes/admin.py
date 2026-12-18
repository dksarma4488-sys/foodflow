"""Administrator catalog, customer, analytics and order-management routes."""
import uuid
from datetime import datetime, timezone

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from routes.security import admin_required
from services.dynamodb_service import CATEGORIES, ORDER_STAGES, get_repository
from services.sns_service import publish_order_event

bp = Blueprint("admin", __name__, url_prefix="/admin")


def _clean(value, limit=160):
    return " ".join((value or "").strip().split())[:limit]


def _restaurant_from_form(existing=None):
    name = _clean(request.form.get("restaurant_name"), 100)
    cuisine = _clean(request.form.get("cuisine"), 80)
    address = _clean(request.form.get("address"), 200)
    image_url = _clean(request.form.get("image_url"), 400)
    description = _clean(request.form.get("description"), 220)
    try:
        rating = min(5.0, max(0.0, float(request.form.get("rating", "4.5"))))
    except ValueError:
        rating = -1
    delivery_time = _clean(request.form.get("delivery_time"), 50)
    if len(name) < 2 or len(cuisine) < 2 or len(address) < 5 or rating < 0 or not delivery_time:
        return None
    row = dict(existing or {})
    row.update({"restaurant_id": row.get("restaurant_id", "rest_" + uuid.uuid4().hex[:12]),
                "restaurant_name": name, "cuisine": cuisine, "address": address,
                "rating": rating, "delivery_time": delivery_time,
                "image_url": image_url if image_url.startswith("/static/") or image_url.startswith("https://") else "/static/images/food-table.jpg",
                "description": description or "A neighbourhood favourite, made fresh to order.",
                "is_active": row.get("is_active", True)})
    return row


def _menu_from_form(existing=None):
    repo = get_repository()
    restaurant_id = _clean(request.form.get("restaurant_id"), 80)
    name = _clean(request.form.get("item_name"), 100)
    category = _clean(request.form.get("category"), 40)
    description = _clean(request.form.get("description"), 260)
    image_url = _clean(request.form.get("image_url"), 400)
    try:
        price = round(float(request.form.get("price", "0")), 2)
    except ValueError:
        price = 0
    if not repo.get_restaurant(restaurant_id) or len(name) < 2 or category not in CATEGORIES or not (0.5 <= price <= 500) or len(description) < 5:
        return None
    row = dict(existing or {})
    row.update({"item_id": row.get("item_id", "item_" + uuid.uuid4().hex[:12]), "restaurant_id": restaurant_id,
                "item_name": name, "category": category, "description": description, "price": price,
                "image_url": image_url if image_url.startswith("/static/") or image_url.startswith("https://") else "/static/images/feast.jpg",
                "availability": request.form.get("availability") == "on"})
    return row


@bp.get("")
@admin_required
def dashboard():
    repo = get_repository()
    users = repo.list_users()
    restaurants = repo.list_restaurants(active_only=False)
    menu_items = repo.list_menu_items()
    orders = repo.list_orders()
    today = datetime.now(timezone.utc).date().isoformat()
    today_orders = [o for o in orders if o.get("created_at", "")[:10] == today]
    revenue = sum(float(o.get("total_amount", 0)) for o in orders if o.get("order_status") == "Delivered")
    return render_template("admin_dashboard.html", total_customers=sum(u.get("role") == "customer" for u in users),
                           total_restaurants=len(restaurants), total_items=len(menu_items), total_orders=len(orders),
                           recent_orders=orders[:6], today_orders=len(today_orders), delivered_revenue=revenue,
                           restaurants={r["restaurant_id"]: r["restaurant_name"] for r in restaurants})


@bp.get("/customers")
@admin_required
def customers():
    users = get_repository().list_users()
    return render_template("admin_customers.html", users=users)


@bp.post("/customers/<user_id>/toggle")
@admin_required
def toggle_customer(user_id):
    repo = get_repository()
    user = repo.get_user(user_id)
    if not user or user.get("role") == "admin":
        flash("That customer account cannot be changed here.", "error")
    elif user_id == g.user["user_id"]:
        flash("You cannot deactivate your own administrator account.", "error")
    else:
        user["is_active"] = not user.get("is_active", True)
        repo.save_user(user)
        flash("Customer account status updated.", "success")
    return redirect(url_for("admin.customers"))


@bp.route("/restaurants", methods=["GET", "POST"])
@admin_required
def restaurants():
    repo = get_repository()
    if request.method == "POST":
        row = _restaurant_from_form()
        if not row:
            flash("Please complete the restaurant fields with a valid rating from 0 to 5.", "error")
        else:
            repo.save_restaurant(row)
            flash("Restaurant added to the catalog.", "success")
            return redirect(url_for("admin.restaurants"))
    rows = repo.list_restaurants(active_only=False)
    counts = {r["restaurant_id"]: len(repo.list_menu_items(restaurant_id=r["restaurant_id"])) for r in rows}
    return render_template("admin_restaurants.html", restaurants=rows, menu_counts=counts)


@bp.route("/restaurants/<restaurant_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_restaurant(restaurant_id):
    repo = get_repository()
    restaurant = repo.get_restaurant(restaurant_id)
    if not restaurant:
        from flask import abort
        abort(404)
    if request.method == "POST":
        row = _restaurant_from_form(restaurant)
        if not row:
            flash("Please check the restaurant fields.", "error")
        else:
            repo.save_restaurant(row)
            flash("Restaurant details saved.", "success")
            return redirect(url_for("admin.restaurants"))
    return render_template("admin_restaurant_form.html", restaurant=restaurant)


@bp.post("/restaurants/<restaurant_id>/toggle")
@admin_required
def toggle_restaurant(restaurant_id):
    repo = get_repository()
    restaurant = repo.get_restaurant(restaurant_id)
    if restaurant:
        restaurant["is_active"] = not restaurant.get("is_active", True)
        repo.save_restaurant(restaurant)
        flash("Restaurant visibility updated.", "success")
    return redirect(url_for("admin.restaurants"))


@bp.get("/menu")
@admin_required
def menu():
    repo = get_repository()
    items = repo.list_menu_items()
    restaurants = {r["restaurant_id"]: r["restaurant_name"] for r in repo.list_restaurants(active_only=False)}
    return render_template("admin_menu.html", items=items, restaurants=restaurants)


@bp.route("/menu/new", methods=["GET", "POST"])
@admin_required
def new_menu_item():
    repo = get_repository()
    if request.method == "POST":
        row = _menu_from_form()
        if not row:
            flash("Please select a restaurant, category, valid price, and complete item details.", "error")
        else:
            repo.save_menu_item(row)
            flash("Menu item created.", "success")
            return redirect(url_for("admin.menu"))
    return render_template("admin_item_form.html", item=None, restaurants=repo.list_restaurants(active_only=False), categories=CATEGORIES)


@bp.route("/menu/<item_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_menu_item(item_id):
    repo = get_repository()
    item = repo.get_menu_item(item_id)
    if not item:
        from flask import abort
        abort(404)
    if request.method == "POST":
        row = _menu_from_form(item)
        if not row:
            flash("Please check the item details and price.", "error")
        else:
            repo.save_menu_item(row)
            flash("Menu item updated.", "success")
            return redirect(url_for("admin.menu"))
    return render_template("admin_item_form.html", item=item, restaurants=repo.list_restaurants(active_only=False), categories=CATEGORIES)


@bp.post("/menu/<item_id>/delete")
@admin_required
def delete_menu_item(item_id):
    repo = get_repository()
    if repo.get_menu_item(item_id):
        repo.delete_menu_item(item_id)
        flash("Menu item removed.", "success")
    return redirect(url_for("admin.menu"))


@bp.route("/orders")
@admin_required
def orders():
    repo = get_repository()
    rows = repo.list_orders()
    users = {u["user_id"]: u for u in repo.list_users()}
    return render_template("admin_orders.html", orders=rows, users=users, stages=ORDER_STAGES)


@bp.post("/orders/<order_id>/status")
@admin_required
def update_order(order_id):
    repo = get_repository()
    order = repo.get_order(order_id)
    new_status = _clean(request.form.get("order_status"), 40)
    if not order or new_status not in ORDER_STAGES:
        flash("Order or status was not recognized.", "error")
        return redirect(url_for("admin.orders"))
    old_index = ORDER_STAGES.index(order["order_status"]) if order["order_status"] in ORDER_STAGES else -1
    new_index = ORDER_STAGES.index(new_status)
    if new_index != old_index + 1:
        flash("Order status must move forward one stage at a time.", "error")
        return redirect(url_for("admin.orders"))
    updated = repo.update_order_status(order_id, new_status, expected_status=order["order_status"])
    if updated:
        publish_order_event(updated, f"status_{new_status.lower().replace(' ', '_')}")
        flash("Order status updated. A notification was attempted.", "success")
    else:
        flash("The order changed in another session; refresh and try again.", "error")
    return redirect(url_for("admin.orders"))

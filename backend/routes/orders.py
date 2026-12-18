"""Customer order history and simulated order tracking."""
from datetime import datetime, timezone

from flask import Blueprint, abort, current_app, g, jsonify, render_template

from routes.security import login_required
from services.dynamodb_service import ORDER_STAGES, get_repository
from services.sns_service import publish_order_event

bp = Blueprint("orders", __name__)


def _simulate_progress(repo, order):
    if not current_app.config.get("SIMULATE_ORDER_PROGRESS") or current_app.config["DATA_BACKEND"] != "mock":
        return order
    try:
        created = datetime.fromisoformat(order["created_at"].replace("Z", "+00:00"))
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        elapsed = max(0, (datetime.now(timezone.utc) - created).total_seconds())
    except (ValueError, TypeError, KeyError):
        return order
    target_index = min(len(ORDER_STAGES) - 1, int(elapsed // 40))
    current_index = ORDER_STAGES.index(order.get("order_status")) if order.get("order_status") in ORDER_STAGES else 0
    for next_index in range(current_index + 1, target_index + 1):
        updated = repo.update_order_status(order["order_id"], ORDER_STAGES[next_index], expected_status=ORDER_STAGES[next_index - 1])
        if updated:
            order = updated
            publish_order_event(order, f"status_{ORDER_STAGES[next_index].lower().replace(' ', '_')}")
        else:
            latest = repo.get_order(order["order_id"])
            if latest:
                order = latest
                break
    return order


@bp.get("/orders")
@login_required
def history():
    orders = get_repository().list_orders(user_id=g.user["user_id"])
    return render_template("orders.html", orders=orders)


@bp.get("/orders/<order_id>")
@login_required
def detail(order_id):
    repo = get_repository()
    order = repo.get_order(order_id)
    if not order:
        abort(404)
    if order.get("user_id") != g.user["user_id"] and g.user.get("role") != "admin":
        abort(403)
    order = _simulate_progress(repo, order)
    restaurant = repo.get_restaurant(order.get("restaurant_id"))
    return render_template("order_detail.html", order=order, restaurant=restaurant,
                           stages=ORDER_STAGES, simulated=current_app.config.get("SIMULATE_ORDER_PROGRESS") and current_app.config["DATA_BACKEND"] == "mock")


@bp.get("/orders/<order_id>/status.json")
@login_required
def status_json(order_id):
    repo = get_repository()
    order = repo.get_order(order_id)
    if not order:
        abort(404)
    if order.get("user_id") != g.user["user_id"] and g.user.get("role") != "admin":
        abort(403)
    order = _simulate_progress(repo, order)
    return jsonify({"order_id": order_id, "order_status": order["order_status"], "updated_at": order.get("updated_at"), "status_history": order.get("status_history", [])})

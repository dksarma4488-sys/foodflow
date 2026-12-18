"""Customer authentication and profile routes."""
import re
import uuid
from datetime import datetime, timezone

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from services.dynamodb_service import get_repository
from routes.security import login_required

bp = Blueprint("auth", __name__)
_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _clean(value, limit=160):
    return " ".join((value or "").strip().split())[:limit]


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("admin.dashboard" if g.user.get("role") == "admin" else "customer.index"))
    if request.method == "POST":
        email = _clean(request.form.get("email"), 254).lower()
        password = request.form.get("password", "")
        user = get_repository().get_user_by_email(email)
        if not user or not user.get("is_active", True) or not check_password_hash(user.get("password_hash", ""), password):
            flash("Email or password is incorrect.", "error")
        else:
            session.clear()
            session["user_id"] = user["user_id"]
            session.permanent = True
            flash(f"Good to see you, {user.get('name', 'there').split()[0]}.", "success")
            if user.get("role") == "admin":
                return redirect(url_for("admin.dashboard"))
            return redirect(url_for("customer.index"))
    return render_template("login.html")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("customer.index"))
    if request.method == "POST":
        name = _clean(request.form.get("name"), 80)
        email = _clean(request.form.get("email"), 254).lower()
        phone = _clean(request.form.get("phone"), 30)
        address = _clean(request.form.get("address"), 240)
        password = request.form.get("password", "")
        errors = []
        if len(name) < 2:
            errors.append("Enter your name.")
        if not _EMAIL.match(email):
            errors.append("Enter a valid email address.")
        if len(phone) < 7:
            errors.append("Enter a phone number with at least 7 characters.")
        if len(address) < 8:
            errors.append("Enter a delivery address.")
        if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
            errors.append("Choose a password with at least 8 characters, including a letter and a number.")
        repo = get_repository()
        if repo.get_user_by_email(email):
            errors.append("An account with that email already exists.")
        if errors:
            for error in errors:
                flash(error, "error")
        else:
            user = {"user_id": uuid.uuid4().hex, "name": name, "email": email, "phone": phone,
                    "password_hash": generate_password_hash(password), "address": address,
                    "role": "customer", "is_active": True, "created_at": datetime.now(timezone.utc).isoformat()}
            repo.save_user(user)
            session.clear()
            session["user_id"] = user["user_id"]
            session.permanent = True
            flash("Your account is ready. Let's find something delicious.", "success")
            return redirect(url_for("customer.index"))
    return render_template("register.html")


@bp.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("customer.index"))


@bp.route("/account", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        name = _clean(request.form.get("name"), 80)
        phone = _clean(request.form.get("phone"), 30)
        address = _clean(request.form.get("address"), 240)
        if len(name) < 2 or len(phone) < 7 or len(address) < 8:
            flash("Please check your name, phone number, and delivery address.", "error")
        else:
            g.user.update(name=name, phone=phone, address=address)
            get_repository().save_user(g.user)
            flash("Your profile has been updated.", "success")
            return redirect(url_for("auth.profile"))
    return render_template("profile.html", user=g.user)

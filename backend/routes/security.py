"""Authentication and role-authorization decorators."""
from functools import wraps

from flask import flash, g, redirect, request, url_for


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not getattr(g, "user", None):
            flash("Please sign in to continue.", "info")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = getattr(g, "user", None)
        if not user:
            flash("Please sign in with an administrator account.", "info")
            return redirect(url_for("auth.login", next=request.path))
        if user.get("role") != "admin":
            from flask import abort
            abort(403)
        return view(*args, **kwargs)
    return wrapped

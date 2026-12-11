"""Who is logged in, and the one place that decides who may open what.

The session keys below are the ones module 1 will fill in on login:
user_id, full_name, role. Until then they are empty and every page is public.
"""
from functools import wraps

from flask import abort, g, redirect, session, url_for

ROLES = ("student", "instructor", "admin")


def load_user():
    """Read the logged-in user out of the session once per request."""
    if "user" not in g:
        g.user = {
            "user_id": session.get("user_id"),
            "full_name": session.get("full_name"),
            "role": session.get("role"),
        }
    return g.user


def current_user():
    return load_user()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not load_user()["user_id"]:
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapped


def role_required(*roles):
    """@role_required("admin") on any view that must not reach a student."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = load_user()
            if not user["user_id"]:
                return redirect(url_for("auth.login"))
            if user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator

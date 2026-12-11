"""Who is logged in, and the one place that decides who may open what.

The session keys the login fills in live here (user_id, role, full_name,
last_seen), together with the two guards every protected route declares. The
idle timeout of FR-AUTH-05 is a before_request hook for the same reason the
role guard is a decorator: it is declared once and cannot be forgotten by a
route.
"""
import time
from datetime import timedelta
from functools import wraps
from urllib.parse import urlsplit

from flask import abort, current_app, flash, g, redirect, request, session, url_for

from app.db import query_one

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


def safe_return_path(value):
    """A path on this site, or None. Another host is never remembered."""
    if not value:
        return None
    if value.startswith("http://") or value.startswith("https://"):
        parts = urlsplit(value)
        if parts.netloc != request.host:
            return None
        value = parts.path + ("?" + parts.query if parts.query else "")
    if not value.startswith("/") or value.startswith("//"):
        return None
    return value


def session_timeout_minutes():
    """The idle period, read from system_setting (FR-AUTH-05, SRS section 2.6).

    The setting is a row so the faculty can change it without a code change;
    the config value is only a fallback for a database that has no row.
    """
    if "session_timeout_minutes" not in g:
        row = query_one(
            "SELECT setting_value FROM system_setting "
            "WHERE setting_key = 'session_timeout_minutes'"
        )
        try:
            minutes = int(row["setting_value"]) if row else 0
        except (TypeError, ValueError):
            minutes = 0
        g.session_timeout_minutes = minutes or current_app.config["SESSION_TIMEOUT_MINUTES"]
    return g.session_timeout_minutes


def enforce_idle_timeout():
    """End a session that has sat idle longer than the setting allows.

    Runs before the view, so a timed-out request never reaches a page that
    would render half of itself: it goes to the login page instead, with the
    page it was opening remembered for after the next sign-in (FR-AUTH-05).
    """
    if request.endpoint == "static" or not session.get("user_id"):
        return None

    minutes = session_timeout_minutes()
    last_seen = session.get("last_seen")
    if last_seen is not None and time.time() - float(last_seen) > minutes * 60:
        if request.method == "GET":
            remembered = safe_return_path(request.full_path.rstrip("?"))
        else:
            remembered = safe_return_path(request.referrer)
        session.clear()
        if remembered:
            session["next"] = remembered
        flash("You were signed out after %d minutes without activity." % minutes, "info")
        return redirect(url_for("auth.login"))

    session.permanent = True
    session["last_seen"] = time.time()
    current_app.permanent_session_lifetime = timedelta(minutes=minutes)
    return None


def init_app(app):
    app.before_request(enforce_idle_timeout)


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

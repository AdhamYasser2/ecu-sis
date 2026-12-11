"""Auth & Users: the real login, logout and a landing page per role."""
import time

from flask import current_app, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from app.auth import bp
from app.db import execute, query_one
from app.security import safe_return_path

HOME_BY_ROLE = {
    "student": "students.index",
    "instructor": "courses.index",
    "admin": "admin.index",
}

# FR-AUTH-02: one message for every refusal that could reveal whether the
# address exists, and a separate one for a lockout that says nothing about
# whether the password was right (FR-AUTH-03).
WRONG_CREDENTIALS = "Wrong email or password."
ACCOUNT_LOCKED = (
    "This account is locked after too many failed sign-in attempts. "
    "Try again in a few minutes."
)
ACCOUNT_DISABLED = "This account is disabled. Ask the department office to enable it."


def _full_name(user_id, role_name):
    if role_name == "Student":
        row = query_one("SELECT full_name FROM student WHERE user_id = %s", (user_id,))
    elif role_name == "Instructor":
        row = query_one("SELECT full_name FROM instructor WHERE user_id = %s", (user_id,))
    else:
        row = None
    return row["full_name"] if row else role_name


def _record_failure(user):
    """Count one failed attempt and lock the account on the last one (FR-AUTH-03).

    The counter stays at the limit while the account is locked; the next login
    attempt after the window has passed starts from zero again.
    """
    attempts = int(user["failed_attempts"] or 0) + 1
    limit = current_app.config["LOGIN_MAX_FAILED_ATTEMPTS"]
    window = current_app.config["LOGIN_LOCKOUT_MINUTES"]
    if attempts >= limit:
        execute(
            "UPDATE `user` SET failed_attempts = %s, "
            "locked_until = DATE_ADD(NOW(), INTERVAL %s MINUTE) "
            "WHERE user_id = %s",
            (attempts, window, user["user_id"]),
        )
    else:
        execute(
            "UPDATE `user` SET failed_attempts = %s WHERE user_id = %s",
            (attempts, user["user_id"]),
        )


def _clear_failures(user_id):
    """A successful login puts the lockout state back to zero (FR-AUTH-03)."""
    execute(
        "UPDATE `user` SET failed_attempts = 0, locked_until = NULL WHERE user_id = %s",
        (user_id,),
    )


@bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for(HOME_BY_ROLE.get(session.get("role"), "auth.dashboard")))

    if request.method != "POST":
        # The idle timeout sends the user here with the page it was opening.
        remembered = safe_return_path(request.args.get("next"))
        if remembered:
            session["next"] = remembered
        return render_template("auth/login.html")

    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""

    row = query_one(
        "SELECT u.user_id, u.password, u.role_id, u.is_active, u.failed_attempts, "
        "       u.locked_until, "
        "       (u.locked_until IS NOT NULL AND u.locked_until > NOW()) AS is_locked, "
        "       r.role_name "
        "FROM `user` u JOIN role r ON r.role_id = u.role_id "
        "WHERE u.email = %s",
        (email,),
    )

    if row is None:
        flash(WRONG_CREDENTIALS, "danger")
        return redirect(url_for("auth.login"))

    # A lockout that has run out gives the account a fresh set of attempts
    # instead of locking it again on the next typo.
    if row["is_locked"]:
        flash(ACCOUNT_LOCKED, "danger")
        return redirect(url_for("auth.login"))
    if row["locked_until"] is not None:
        _clear_failures(row["user_id"])
        row["failed_attempts"] = 0

    if not row["is_active"]:
        flash(ACCOUNT_DISABLED, "danger")
        return redirect(url_for("auth.login"))

    if not check_password_hash(row["password"], password):
        _record_failure(row)
        flash(WRONG_CREDENTIALS, "danger")
        return redirect(url_for("auth.login"))

    _clear_failures(row["user_id"])

    target = safe_return_path(session.pop("next", None))
    role = row["role_name"].lower()
    session.clear()
    session["user_id"] = row["user_id"]
    session["role"] = role
    session["full_name"] = _full_name(row["user_id"], row["role_name"])
    session["last_seen"] = time.time()
    session.permanent = True
    flash("Welcome back, %s." % session["full_name"], "success")
    return redirect(target or url_for(HOME_BY_ROLE.get(role, "auth.dashboard")))


@bp.route("/logout")
def logout():
    session.clear()
    flash("You are logged out.", "info")
    return redirect(url_for("auth.login"))


@bp.route("/dashboard")
def dashboard():
    return render_template(
        "placeholder.html",
        module_name="Auth & Users",
        step="1",
        module_note="You are signed in. Logout and the role guard come next.",
    )


@bp.route("/")
def index():
    return redirect(url_for("auth.dashboard"))

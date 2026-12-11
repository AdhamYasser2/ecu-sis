"""Auth & Users: the real login, logout and a landing page per role."""
from flask import flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from app.auth import bp
from app.db import query_one

HOME_BY_ROLE = {
    "student": "students.index",
    "instructor": "courses.index",
    "admin": "admin.index",
}


def _full_name(user_id, role_name):
    if role_name == "Student":
        row = query_one("SELECT full_name FROM student WHERE user_id = %s", (user_id,))
    elif role_name == "Instructor":
        row = query_one("SELECT full_name FROM instructor WHERE user_id = %s", (user_id,))
    else:
        row = None
    return row["full_name"] if row else role_name


@bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for(HOME_BY_ROLE.get(session.get("role"), "auth.dashboard")))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        row = query_one(
            "SELECT u.user_id, u.password, u.role_id, r.role_name "
            "FROM `user` u JOIN role r ON r.role_id = u.role_id "
            "WHERE u.email = %s",
            (email,),
        )

        if row is None or not check_password_hash(row["password"], password):
            flash("Wrong email or password.", "danger")
            return redirect(url_for("auth.login"))

        role = row["role_name"].lower()
        session.clear()
        session["user_id"] = row["user_id"]
        session["role"] = role
        session["full_name"] = _full_name(row["user_id"], row["role_name"])
        flash("Welcome back, %s." % session["full_name"], "success")
        return redirect(url_for(HOME_BY_ROLE.get(role, "auth.dashboard")))

    return render_template("auth/login.html")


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

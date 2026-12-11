"""Admin dashboard. Placeholder route only: the real module lands in step 6."""
from flask import render_template

from app.admin import bp


@bp.route("/")
def index():
    return render_template(
        "placeholder.html",
        module_name="Admin dashboard",
        step="6",
        module_note="Periods, CRUD screens, users and the activity log.",
    )

"""Students. Placeholder route only: the real module lands in step 2."""
from flask import render_template

from app.students import bp


@bp.route("/")
def index():
    return render_template(
        "placeholder.html",
        module_name="Students",
        step="2",
        module_note="Profile and academic record.",
    )

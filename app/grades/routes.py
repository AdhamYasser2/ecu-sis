"""Grades and GPA. Placeholder route only: the real module lands in step 4."""
from flask import render_template

from app.grades import bp


@bp.route("/")
def index():
    return render_template(
        "placeholder.html",
        module_name="Grades and GPA",
        step="4",
        module_note="Grade entry, publishing and the GPA.",
    )

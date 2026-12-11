"""Courses and Registration. Placeholder route only: the real module lands in step 3."""
from flask import render_template

from app.courses import bp


@bp.route("/")
def index():
    return render_template(
        "placeholder.html",
        module_name="Courses and Registration",
        step="3",
        module_note="Catalog, sections and the five registration checks.",
    )

"""Finance. Placeholder route only: the real module lands in step 5."""
from flask import render_template

from app.finance import bp


@bp.route("/")
def index():
    return render_template(
        "placeholder.html",
        module_name="Finance",
        step="5",
        module_note="Invoices, payments and receipts.",
    )

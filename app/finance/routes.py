"""Finance: invoices, payments and balances.

A student sees their own invoices and what they still owe. An admin records a
payment; recording it writes the payment row and moves the invoice balance in
the same transaction, so the two can never disagree.
"""
from datetime import date

from flask import abort, flash, redirect, render_template, request, session, url_for

from app.db import execute, query_all, query_one, transaction
from app.finance import bp
from app.security import login_required

PAYMENT_METHODS = ("Cash", "Bank Transfer", "Card", "Fawry")


def _my_student_id():
    row = query_one(
        "SELECT student_id FROM student WHERE user_id = %s", (session.get("user_id"),)
    )
    return row["student_id"] if row else None


def _next_reference():
    today = date.today()
    used = query_one(
        "SELECT COUNT(*) AS n FROM payment WHERE payment_date = %s", (today,)
    )["n"]
    return "RCPT-%s-%04d" % (today.strftime("%Y%m%d"), used + 1)


@bp.route("/")
@login_required
def index():
    role = session.get("role")

    if role == "student":
        student_id = _my_student_id()
        if student_id is None:
            flash("No student record is linked to your account.", "warning")
            return render_template("finance/index.html", role=role, invoices=[])
        invoices = query_all(
            "SELECT i.invoice_id, i.total_amount, i.remaining_balance, i.due_date, "
            "       i.status, sem.semester_name, sem.academic_year "
            "FROM invoice i "
            "JOIN semester sem ON sem.semester_id = i.semester_id "
            "WHERE i.student_id = %s "
            "ORDER BY i.due_date DESC",
            (student_id,),
        )
        return render_template("finance/index.html", role=role, invoices=invoices)

    if role != "admin":
        abort(403)

    invoices = query_all(
        "SELECT i.invoice_id, s.full_name, s.student_id, i.total_amount, "
        "       i.remaining_balance, i.due_date, i.status, "
        "       sem.semester_name, sem.academic_year "
        "FROM invoice i "
        "JOIN student s ON s.student_id = i.student_id "
        "JOIN semester sem ON sem.semester_id = i.semester_id "
        "ORDER BY i.due_date DESC, s.full_name"
    )
    totals = query_one(
        "SELECT COALESCE(SUM(total_amount), 0) AS billed, "
        "       COALESCE(SUM(remaining_balance), 0) AS outstanding "
        "FROM invoice"
    )
    return render_template(
        "finance/index.html", role=role, invoices=invoices, totals=totals
    )


@bp.route("/invoice/<int:invoice_id>", methods=["GET", "POST"])
@login_required
def invoice(invoice_id):
    role = session.get("role")

    row = query_one(
        "SELECT i.invoice_id, i.student_id, i.total_amount, i.remaining_balance, "
        "       i.due_date, i.status, s.full_name, "
        "       sem.semester_name, sem.academic_year "
        "FROM invoice i "
        "JOIN student s ON s.student_id = i.student_id "
        "JOIN semester sem ON sem.semester_id = i.semester_id "
        "WHERE i.invoice_id = %s",
        (invoice_id,),
    )
    if row is None:
        abort(404)

    if role == "student" and _my_student_id() != row["student_id"]:
        abort(403)
    if role not in ("student", "admin"):
        abort(403)

    if request.method == "POST":
        if role != "admin":
            abort(403)

        raw = (request.form.get("amount") or "").strip()
        method = request.form.get("payment_method") or "Cash"
        if method not in PAYMENT_METHODS:
            method = "Cash"

        try:
            amount = float(raw)
        except ValueError:
            flash("Enter the amount as a number.", "danger")
            return redirect(url_for("finance.invoice", invoice_id=invoice_id))

        remaining = float(row["remaining_balance"])
        if amount <= 0:
            flash("The amount has to be more than zero.", "danger")
            return redirect(url_for("finance.invoice", invoice_id=invoice_id))
        if amount > remaining:
            flash("That is more than the %.2f still owed." % remaining, "danger")
            return redirect(url_for("finance.invoice", invoice_id=invoice_id))

        new_balance = round(remaining - amount, 2)
        new_status = "Paid" if new_balance == 0 else "Partial"
        reference = _next_reference()

        with transaction() as cursor:
            cursor.execute(
                "INSERT INTO payment (invoice_id, amount, payment_date, payment_method, "
                "reference_no, status, recorded_by) "
                "VALUES (%s, %s, %s, %s, %s, 'Completed', %s)",
                (invoice_id, amount, date.today(), method, reference,
                 session.get("user_id")),
            )
            cursor.execute(
                "UPDATE invoice SET remaining_balance = %s, status = %s "
                "WHERE invoice_id = %s",
                (new_balance, new_status, invoice_id),
            )

        flash("Payment %s recorded. Balance is now %.2f." % (reference, new_balance), "success")
        return redirect(url_for("finance.invoice", invoice_id=invoice_id))

    payments = query_all(
        "SELECT amount, payment_date, payment_method, reference_no, status "
        "FROM payment WHERE invoice_id = %s "
        "ORDER BY payment_date DESC, payment_id DESC",
        (invoice_id,),
    )

    return render_template(
        "finance/invoice.html",
        invoice=row,
        payments=payments,
        role=role,
        methods=PAYMENT_METHODS,
    )

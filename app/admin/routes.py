"""Admin dashboard: the numbers an administrator wants on one screen."""
from flask import abort, render_template, session

from app.admin import bp
from app.db import query_all, query_one
from app.security import login_required


@bp.route("/")
@login_required
def index():
    if session.get("role") != "admin":
        abort(403)

    counts = query_one(
        "SELECT (SELECT COUNT(*) FROM student) AS students, "
        "       (SELECT COUNT(*) FROM instructor) AS instructors, "
        "       (SELECT COUNT(*) FROM course) AS courses, "
        "       (SELECT COUNT(*) FROM section) AS sections, "
        "       (SELECT COUNT(*) FROM registration) AS registrations, "
        "       (SELECT COUNT(*) FROM grade WHERE status = 'Published') AS published, "
        "       (SELECT COUNT(*) FROM grade WHERE status = 'Draft') AS drafts"
    )

    money = query_one(
        "SELECT COALESCE(SUM(total_amount), 0) AS billed, "
        "       COALESCE(SUM(remaining_balance), 0) AS outstanding "
        "FROM invoice"
    )

    recent = query_all(
        "SELECT s.full_name, c.course_code, r.registration_date "
        "FROM registration r "
        "JOIN student s ON s.student_id = r.student_id "
        "JOIN section sec ON sec.section_id = r.section_id "
        "JOIN course c ON c.course_id = sec.course_id "
        "ORDER BY r.registration_id DESC LIMIT 6"
    )

    unpaid = query_all(
        "SELECT i.invoice_id, s.full_name, i.remaining_balance, i.due_date "
        "FROM invoice i "
        "JOIN student s ON s.student_id = i.student_id "
        "WHERE i.remaining_balance > 0 "
        "ORDER BY i.remaining_balance DESC LIMIT 6"
    )

    return render_template(
        "admin/index.html",
        counts=counts,
        money=money,
        recent=recent,
        unpaid=unpaid,
    )

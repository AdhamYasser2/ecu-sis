"""Grades and GPA.

A student sees only published grades. An instructor enters grades for their own
sections, saves them as drafts, and publishes them when they are ready. An admin
sees every grade.
"""
from flask import abort, flash, redirect, render_template, request, session, url_for

from app.activity import log_activity
from app.db import execute, query_all, query_one
from app.grades import bp
from app.security import login_required


def _my_student_id():
    row = query_one(
        "SELECT student_id FROM student WHERE user_id = %s", (session.get("user_id"),)
    )
    return row["student_id"] if row else None


def _my_instructor_id():
    row = query_one(
        "SELECT instructor_id FROM instructor WHERE user_id = %s",
        (session.get("user_id"),),
    )
    return row["instructor_id"] if row else None


def _scale_for(value):
    return query_one(
        "SELECT letter_grade, grade_points FROM grading_scale "
        "WHERE %s BETWEEN min_score AND max_score",
        (value,),
    )


def _published_grades(student_id):
    return query_all(
        "SELECT c.course_code, c.course_name, c.credit_hours, "
        "       g.grade_value, g.letter_grade, gs.grade_points, "
        "       sem.semester_name, sem.academic_year "
        "FROM grade g "
        "JOIN registration r ON r.registration_id = g.registration_id "
        "JOIN section sec ON sec.section_id = r.section_id "
        "JOIN course c ON c.course_id = sec.course_id "
        "JOIN semester sem ON sem.semester_id = sec.semester_id "
        "LEFT JOIN grading_scale gs ON gs.letter_grade = g.letter_grade "
        "WHERE r.student_id = %s AND g.status = 'Published' "
        "ORDER BY sem.semester_id DESC, c.course_code",
        (student_id,),
    )


def _gpa(rows):
    credits = 0.0
    points = 0.0
    for row in rows:
        if row["grade_points"] is None:
            continue
        hours = float(row["credit_hours"])
        credits += hours
        points += float(row["grade_points"]) * hours
    return round(points / credits, 2) if credits else None


def _score(value):
    """Print a score the way the audit row should read it."""
    return "-" if value is None else "%.2f" % float(value)


def _snapshot(row):
    """One grade as the activity log should read it: 'Published: 85.00 (A-)'."""
    if row is None:
        return None
    return "%s: %s (%s)" % (
        row["status"], _score(row["grade_value"]), row["letter_grade"] or "-"
    )


def _same_score(existing, value, letter):
    return (
        existing["grade_value"] is not None
        and float(existing["grade_value"]) == value
        and existing["letter_grade"] == letter
    )


def _when(moment):
    """A publication time the way a person reads it."""
    return moment.strftime("%d %b %Y at %H:%M") if moment else "an earlier date"


def _log_published_change(existing, value, letter, status, record_id):
    """Every change a student can see leaves a row in the activity log.

    A draft that becomes published writes a PUBLISH row (FR-GRD-03, and the
    action list in the schema's comment on activity_log). A change to a grade
    that was already published writes an UPDATE row with the old value, the
    new value and the user, so a correction can be explained later (FR-GRD-04).
    """
    old_status = existing["status"] if existing else None

    if old_status == "Published":
        if status == "Published" and _same_score(existing, value, letter):
            return
        action = "UPDATE"
    elif status == "Published" and old_status in (None, "Draft"):
        action = "PUBLISH"
    else:
        return

    log_activity(
        action,
        "grade",
        record_id,
        old_value=_snapshot(existing),
        new_value=_snapshot({"status": status, "grade_value": value, "letter_grade": letter}),
        user_id=session.get("user_id"),
    )


@bp.route("/")
@login_required
def index():
    role = session.get("role")

    if role == "student":
        student_id = _my_student_id()
        if student_id is None:
            flash("No student record is linked to your account.", "warning")
            return render_template("grades/index.html", role=role, rows=[], gpa=None)
        rows = _published_grades(student_id)
        return render_template("grades/index.html", role=role, rows=rows, gpa=_gpa(rows))

    if role == "instructor":
        sections = query_all(
            "SELECT sec.section_id, sec.section_number, sec.day_of_week, sec.room, "
            "       DATE_FORMAT(sec.start_time, '%%H:%%i') AS start_time, "
            "       c.course_code, c.course_name, "
            "       sem.semester_name, sem.academic_year, "
            "       (SELECT COUNT(*) FROM registration r "
            "        WHERE r.section_id = sec.section_id) AS student_count "
            "FROM section sec "
            "JOIN course c ON c.course_id = sec.course_id "
            "JOIN semester sem ON sem.semester_id = sec.semester_id "
            "WHERE sec.instructor_id = %s "
            "ORDER BY sem.semester_id DESC, c.course_code",
            (_my_instructor_id(),),
        )
        return render_template("grades/index.html", role=role, sections=sections)

    rows = query_all(
        "SELECT s.full_name, s.student_id, c.course_code, c.course_name, "
        "       g.grade_value, g.letter_grade, g.status "
        "FROM grade g "
        "JOIN registration r ON r.registration_id = g.registration_id "
        "JOIN student s ON s.student_id = r.student_id "
        "JOIN section sec ON sec.section_id = r.section_id "
        "JOIN course c ON c.course_id = sec.course_id "
        "ORDER BY s.full_name, c.course_code"
    )
    return render_template("grades/index.html", role=role, rows=rows)


@bp.route("/section/<int:section_id>", methods=["GET", "POST"])
@login_required
def section(section_id):
    role = session.get("role")
    if role not in ("instructor", "admin"):
        abort(403)

    sec = query_one(
        "SELECT sec.section_id, sec.section_number, sec.instructor_id, "
        "       c.course_code, c.course_name, "
        "       sem.semester_name, sem.academic_year "
        "FROM section sec "
        "JOIN course c ON c.course_id = sec.course_id "
        "JOIN semester sem ON sem.semester_id = sec.semester_id "
        "WHERE sec.section_id = %s",
        (section_id,),
    )
    if sec is None:
        abort(404)

    instructor_id = _my_instructor_id()
    if role == "instructor" and sec["instructor_id"] != instructor_id:
        abort(403)

    if request.method == "POST":
        registration_id = request.form.get("registration_id", type=int)
        raw = (request.form.get("grade_value") or "").strip()
        publish = request.form.get("action") == "publish"

        if registration_id is None or not raw:
            flash("Enter a grade first.", "danger")
            return redirect(url_for("grades.section", section_id=section_id))

        try:
            value = float(raw)
        except ValueError:
            flash("The grade has to be a number.", "danger")
            return redirect(url_for("grades.section", section_id=section_id))

        if not 0 <= value <= 100:
            flash("The grade has to be between 0 and 100.", "danger")
            return redirect(url_for("grades.section", section_id=section_id))

        belongs = query_one(
            "SELECT registration_id FROM registration "
            "WHERE registration_id = %s AND section_id = %s",
            (registration_id, section_id),
        )
        if belongs is None:
            abort(400)

        scale = _scale_for(value)
        letter = scale["letter_grade"] if scale else None
        status = "Published" if publish else "Draft"

        existing = query_one(
            "SELECT grade_id, grade_value, letter_grade, status, published_at "
            "FROM grade WHERE registration_id = %s",
            (registration_id,),
        )

        # FR-GRD-03: taking a published grade back is an admin action, and the
        # admin is told the student has already seen it.
        reversing = bool(
            existing and existing["status"] == "Published" and status == "Draft"
        )
        if reversing:
            if role != "admin":
                flash(
                    "That grade is already published and the student has seen it. "
                    "Only an admin can take it back to draft.",
                    "danger",
                )
                return redirect(url_for("grades.section", section_id=section_id))
            flash(
                "Grade returned to draft. The student has already seen the "
                "published grade, published on %s." % _when(existing["published_at"]),
                "warning",
            )

        if existing:
            execute(
                "UPDATE grade SET grade_value = %s, letter_grade = %s, status = %s, "
                "published_at = CASE WHEN %s = 'Published' AND published_at IS NULL "
                "                    THEN NOW() ELSE published_at END, "
                "last_updated_by = %s WHERE grade_id = %s",
                (value, letter, status, status, session.get("user_id"),
                 existing["grade_id"]),
            )
            _log_published_change(existing, value, letter, status, existing["grade_id"])
        else:
            grade_id = execute(
                "INSERT INTO grade (registration_id, grade_value, letter_grade, status, "
                "published_at, last_updated_by) "
                "VALUES (%s, %s, %s, %s, "
                "CASE WHEN %s = 'Published' THEN NOW() ELSE NULL END, %s)",
                (registration_id, value, letter, status, status, session.get("user_id")),
            )
            _log_published_change(None, value, letter, status, grade_id)

        if not reversing:
            flash(
                "Grade published." if publish else "Grade saved as a draft.",
                "success",
            )
        return redirect(url_for("grades.section", section_id=section_id))

    students = query_all(
        "SELECT r.registration_id, s.student_id, s.full_name, s.academic_level, "
        "       g.grade_value, g.letter_grade, g.status "
        "FROM registration r "
        "JOIN student s ON s.student_id = r.student_id "
        "LEFT JOIN grade g ON g.registration_id = r.registration_id "
        "WHERE r.section_id = %s "
        "ORDER BY s.full_name",
        (section_id,),
    )
    return render_template("grades/section.html", sec=sec, students=students)

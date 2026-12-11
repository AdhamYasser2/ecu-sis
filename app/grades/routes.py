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


def _log_correction(existing, value, letter, status):
    """FR-GRD-04: a grade the student has already seen must stay explainable.

    Only a published grade is logged. Editing a draft corrects nothing the
    student has seen, and the draft is invisible to them anyway.
    """
    if existing["status"] != "Published":
        return
    unchanged = (
        existing["grade_value"] is not None
        and float(existing["grade_value"]) == value
        and existing["letter_grade"] == letter
        and status == "Published"
    )
    if unchanged:
        return
    log_activity(
        "UPDATE",
        "grade",
        existing["grade_id"],
        old_value="Published: %s (%s)" % (_score(existing["grade_value"]),
                                          existing["letter_grade"]),
        new_value="%s: %s (%s)" % (status, _score(value), letter),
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
            "SELECT grade_id, grade_value, letter_grade, status FROM grade "
            "WHERE registration_id = %s",
            (registration_id,),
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
            _log_correction(existing, value, letter, status)
        else:
            execute(
                "INSERT INTO grade (registration_id, grade_value, letter_grade, status, "
                "published_at, last_updated_by) "
                "VALUES (%s, %s, %s, %s, "
                "CASE WHEN %s = 'Published' THEN NOW() ELSE NULL END, %s)",
                (registration_id, value, letter, status, status, session.get("user_id")),
            )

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

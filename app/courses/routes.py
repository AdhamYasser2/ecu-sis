"""Courses: the catalog, the sections offered, and registration.

A student browses the catalog and registers in a section while there is room.
An instructor sees the sections they teach. An admin sees the whole catalog.
"""
from flask import abort, flash, redirect, render_template, request, session, url_for

from app.courses import bp
from app.db import execute, query_all, query_one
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


def _current_semester():
    return query_one(
        "SELECT semester_id, semester_name, academic_year FROM semester "
        "ORDER BY academic_year DESC, semester_id DESC LIMIT 1"
    )


@bp.route("/")
@login_required
def index():
    role = session.get("role")

    if role == "instructor":
        sections = query_all(
            "SELECT sec.section_id, sec.section_number, sec.day_of_week, sec.room, "
            "       DATE_FORMAT(sec.start_time, '%%H:%%i') AS start_time, "
            "       DATE_FORMAT(sec.end_time, '%%H:%%i') AS end_time, "
            "       c.course_code, c.course_name, "
            "       sem.semester_name, sem.academic_year, "
            "       (SELECT COUNT(*) FROM registration r "
            "        WHERE r.section_id = sec.section_id) AS enrolled, "
            "       sec.capacity "
            "FROM section sec "
            "JOIN course c ON c.course_id = sec.course_id "
            "JOIN semester sem ON sem.semester_id = sec.semester_id "
            "WHERE sec.instructor_id = %s "
            "ORDER BY sem.academic_year DESC, c.course_code",
            (_my_instructor_id(),),
        )
        return render_template("courses/index.html", role=role, sections=sections)

    courses = query_all(
        "SELECT c.course_id, c.course_code, c.course_name, c.credit_hours, c.department, "
        "       (SELECT COUNT(*) FROM section s WHERE s.course_id = c.course_id) "
        "         AS section_count "
        "FROM course c ORDER BY c.course_code"
    )
    return render_template("courses/index.html", role=role, courses=courses)


@bp.route("/<int:course_id>", methods=["GET", "POST"])
@login_required
def detail(course_id):
    role = session.get("role")

    if request.method == "POST":
        if role != "student":
            abort(403)
        section_id = request.form.get("section_id", type=int)
        if section_id is None:
            abort(400)
        return redirect(url_for("courses.register", section_id=section_id))

    course = query_one(
        "SELECT course_id, course_code, course_name, credit_hours, department "
        "FROM course WHERE course_id = %s",
        (course_id,),
    )
    if course is None:
        abort(404)

    prerequisites = query_all(
        "SELECT c2.course_code, c2.course_name "
        "FROM course_prerequisite p "
        "JOIN course c2 ON c2.course_id = p.prerequisite_course_id "
        "WHERE p.course_id = %s "
        "ORDER BY c2.course_code",
        (course_id,),
    )

    semester = _current_semester()
    student_id = _my_student_id() or 0

    sections = query_all(
        "SELECT sec.section_id, sec.section_number, sec.capacity, sec.day_of_week, sec.room, "
        "       DATE_FORMAT(sec.start_time, '%%H:%%i') AS start_time, "
        "       DATE_FORMAT(sec.end_time, '%%H:%%i') AS end_time, "
        "       i.full_name AS instructor_name, "
        "       (SELECT COUNT(*) FROM registration r "
        "        WHERE r.section_id = sec.section_id) AS enrolled, "
        "       (SELECT COUNT(*) FROM registration r2 "
        "        WHERE r2.section_id = sec.section_id AND r2.student_id = %s) AS mine "
        "FROM section sec "
        "LEFT JOIN instructor i ON i.instructor_id = sec.instructor_id "
        "WHERE sec.course_id = %s AND sec.semester_id = %s "
        "ORDER BY sec.section_number",
        (student_id, course_id, semester["semester_id"]),
    )

    return render_template(
        "courses/detail.html",
        course=course,
        prerequisites=prerequisites,
        sections=sections,
        semester=semester,
        role=role,
    )


@bp.route("/register/<int:section_id>", methods=["POST"])
@login_required
def register(section_id):
    if session.get("role") != "student":
        abort(403)

    student_id = _my_student_id()
    if student_id is None:
        flash("No student record is linked to your account.", "danger")
        return redirect(url_for("courses.index"))

    section = query_one(
        "SELECT sec.section_id, sec.course_id, sec.capacity, c.course_code "
        "FROM section sec JOIN course c ON c.course_id = sec.course_id "
        "WHERE sec.section_id = %s",
        (section_id,),
    )
    if section is None:
        abort(404)

    already = query_one(
        "SELECT registration_id FROM registration "
        "WHERE student_id = %s AND section_id = %s",
        (student_id, section_id),
    )
    if already:
        flash("You are already registered in that section.", "info")
        return redirect(url_for("courses.detail", course_id=section["course_id"]))

    enrolled = query_one(
        "SELECT COUNT(*) AS n FROM registration WHERE section_id = %s", (section_id,)
    )["n"]
    if enrolled >= section["capacity"]:
        flash("That section is full.", "danger")
        return redirect(url_for("courses.detail", course_id=section["course_id"]))

    execute(
        "INSERT INTO registration (student_id, section_id, registration_date, status) "
        "VALUES (%s, %s, CURDATE(), 'Registered')",
        (student_id, section_id),
    )
    flash("You are registered in %s." % section["course_code"], "success")
    return redirect(url_for("courses.detail", course_id=section["course_id"]))

"""Students: the profile and the academic record.

A student sees only their own record. An instructor sees the students in the
sections they teach. An admin sees everybody.
"""
from flask import abort, flash, redirect, render_template, session, url_for

from app.db import query_all, query_one
from app.security import login_required
from app.students import bp


def _my_student_id():
    row = query_one(
        "SELECT student_id FROM student WHERE user_id = %s", (session.get("user_id"),)
    )
    return row["student_id"] if row else None


@bp.route("/")
@login_required
def index():
    role = session.get("role")

    if role == "student":
        student_id = _my_student_id()
        if student_id is None:
            flash("No student record is linked to your account.", "warning")
            return render_template("students/index.html", students=[], role=role)
        return redirect(url_for("students.detail", student_id=student_id))

    if role == "admin":
        students = query_all(
            "SELECT student_id, full_name, department, academic_level, phone "
            "FROM student ORDER BY full_name"
        )
    else:
        students = query_all(
            "SELECT DISTINCT s.student_id, s.full_name, s.department, "
            "       s.academic_level, s.phone "
            "FROM student s "
            "JOIN registration r ON r.student_id = s.student_id "
            "JOIN section sec ON sec.section_id = r.section_id "
            "JOIN instructor i ON i.instructor_id = sec.instructor_id "
            "WHERE i.user_id = %s "
            "ORDER BY s.full_name",
            (session.get("user_id"),),
        )

    return render_template("students/index.html", students=students, role=role)


@bp.route("/<int:student_id>")
@login_required
def detail(student_id):
    role = session.get("role")

    if role == "student" and _my_student_id() != student_id:
        abort(403)

    student = query_one(
        "SELECT student_id, full_name, department, academic_level, phone, "
        "       address, personal_email "
        "FROM student WHERE student_id = %s",
        (student_id,),
    )
    if student is None:
        abort(404)

    registrations = query_all(
        "SELECT r.status, "
        "       c.course_code, c.course_name, c.credit_hours, "
        "       sec.section_number, sec.day_of_week, sec.room, "
        "       DATE_FORMAT(sec.start_time, '%%H:%%i') AS start_time, "
        "       DATE_FORMAT(sec.end_time, '%%H:%%i') AS end_time, "
        "       sem.semester_name, sem.academic_year, "
        "       i.full_name AS instructor_name "
        "FROM registration r "
        "JOIN section sec ON sec.section_id = r.section_id "
        "JOIN course c ON c.course_id = sec.course_id "
        "JOIN semester sem ON sem.semester_id = sec.semester_id "
        "LEFT JOIN instructor i ON i.instructor_id = sec.instructor_id "
        "WHERE r.student_id = %s "
        "ORDER BY sem.semester_id DESC, c.course_code",
        (student_id,),
    )

    return render_template(
        "students/detail.html",
        student=student,
        registrations=registrations,
        role=role,
    )

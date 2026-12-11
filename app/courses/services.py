"""The registration rules, in one place and inside one transaction.

FR-REG-02 fixes both the checks and the order they run in. Each check raises
RegistrationRefused with a sentence a student can act on; the route turns that
sentence into a flash message and knows nothing else about the rules.

FR-REG-04 is the reason this is a service and not five calls from the route:
the section row is locked first, so two students asking for the last seat are
served one after the other, and the seat count and the registration row commit
together or not at all.
"""
from app.db import transaction


class RegistrationRefused(Exception):
    """One of the rules said no. str(exception) is the message for the student."""


def register_student(student_id, section_id):
    """Run the five checks and record the registration, or change nothing.

    Returns the section as a dict (course_code, course_id) so the caller can
    name the course in its success message.
    """
    with transaction() as cursor:
        section = _lock_section(cursor, section_id)
        dropped = _duplicate_or_dropped_row(cursor, student_id, section_id)
        period = _check_registration_period(cursor, section)
        _check_prerequisites(cursor, student_id, section)
        _check_credit_limit(cursor, student_id, section, period)
        _check_timetable(cursor, student_id, section)
        _check_free_seat(cursor, section)
        _save(cursor, student_id, section_id, dropped)
    return section


def _lock_section(cursor, section_id):
    """Lock the section row and read the course it belongs to (FR-REG-04)."""
    cursor.execute(
        "SELECT section_id, course_id, semester_id, capacity, day_of_week, "
        "       DATE_FORMAT(start_time, '%%H:%%i') AS start_time, "
        "       DATE_FORMAT(end_time, '%%H:%%i') AS end_time "
        "FROM section WHERE section_id = %s FOR UPDATE",
        (section_id,),
    )
    section = cursor.fetchone()
    if section is None:
        raise RegistrationRefused("That section is no longer offered.")
    cursor.execute(
        "SELECT course_code, course_name, credit_hours FROM course WHERE course_id = %s",
        (section["course_id"],),
    )
    section.update(cursor.fetchone())
    return section


def _duplicate_or_dropped_row(cursor, student_id, section_id):
    """FR-REG-03: one row per student per section; a dropped row comes back."""
    cursor.execute(
        "SELECT registration_id, status FROM registration "
        "WHERE student_id = %s AND section_id = %s FOR UPDATE",
        (student_id, section_id),
    )
    row = cursor.fetchone()
    if row is not None and row["status"] == "Registered":
        raise RegistrationRefused("You are already registered in that section.")
    return row


def _check_registration_period(cursor, section):
    """Rule 1: the period is open and the clock is inside its window."""
    cursor.execute(
        "SELECT period_id, max_credit_hours, is_open, "
        "       (NOW() BETWEEN registration_opens AND registration_closes) AS in_window "
        "FROM registration_period WHERE semester_id = %s",
        (section["semester_id"],),
    )
    period = cursor.fetchone()
    if period is None or not period["is_open"] or not period["in_window"]:
        raise RegistrationRefused(
            "Registration is closed for this semester, so %s cannot be added now."
            % section["course_code"]
        )
    return period


def _check_prerequisites(cursor, student_id, section):
    """Rule 2: every prerequisite is covered by a published passing grade."""
    cursor.execute(
        "SELECT c2.course_code "
        "FROM course_prerequisite p "
        "JOIN course c2 ON c2.course_id = p.prerequisite_course_id "
        "WHERE p.course_id = %s AND NOT EXISTS ("
        "    SELECT 1 FROM grade g "
        "    JOIN registration r ON r.registration_id = g.registration_id "
        "    JOIN section s ON s.section_id = r.section_id "
        "    JOIN grading_scale gs ON gs.letter_grade = g.letter_grade "
        "    WHERE r.student_id = %s AND s.course_id = p.prerequisite_course_id "
        "      AND g.status = 'Published' AND gs.is_passing = 1) "
        "ORDER BY c2.course_code",
        (section["course_id"], student_id),
    )
    missing = [row["course_code"] for row in cursor.fetchall()]
    if missing:
        raise RegistrationRefused(
            "You have not passed %s yet, and %s needs it first."
            % (" and ".join(missing), section["course_code"])
        )


def _check_credit_limit(cursor, student_id, section, period):
    """Rule 3: this course must not push the semester over max_credit_hours."""
    cursor.execute(
        "SELECT COALESCE(SUM(c.credit_hours), 0) AS hours "
        "FROM registration r "
        "JOIN section s ON s.section_id = r.section_id "
        "JOIN course c ON c.course_id = s.course_id "
        "WHERE r.student_id = %s AND r.status = 'Registered' AND s.semester_id = %s",
        (student_id, section["semester_id"]),
    )
    taken = int(cursor.fetchone()["hours"])
    total = taken + int(section["credit_hours"])
    limit = int(period["max_credit_hours"])
    if total > limit:
        raise RegistrationRefused(
            "Adding %s would take you to %d credit hours this semester, "
            "and the limit is %d." % (section["course_code"], total, limit)
        )


def _check_timetable(cursor, student_id, section):
    """Rule 4: no overlap with a section the student already sits in."""
    cursor.execute(
        "SELECT c.course_code, sec.day_of_week, "
        "       DATE_FORMAT(sec.start_time, '%%H:%%i') AS start_time, "
        "       DATE_FORMAT(sec.end_time, '%%H:%%i') AS end_time "
        "FROM registration r "
        "JOIN section sec ON sec.section_id = r.section_id "
        "JOIN course c ON c.course_id = sec.course_id "
        "JOIN section new ON new.section_id = %s "
        "WHERE r.student_id = %s AND r.status = 'Registered' "
        "  AND sec.semester_id = new.semester_id "
        "  AND sec.day_of_week = new.day_of_week "
        "  AND sec.start_time < new.end_time "
        "  AND sec.end_time > new.start_time "
        "LIMIT 1",
        (section["section_id"], student_id),
    )
    clash = cursor.fetchone()
    if clash is not None:
        raise RegistrationRefused(
            "%s meets %s %s to %s, which overlaps %s (%s %s to %s)."
            % (section["course_code"], section["day_of_week"],
               section["start_time"], section["end_time"],
               clash["course_code"], clash["day_of_week"],
               clash["start_time"], clash["end_time"])
        )


def _check_free_seat(cursor, section):
    """Rule 5: the last seat cannot be promised to two students."""
    cursor.execute(
        "SELECT COUNT(*) AS taken FROM registration "
        "WHERE section_id = %s AND status = 'Registered'",
        (section["section_id"],),
    )
    taken = int(cursor.fetchone()["taken"])
    if taken >= int(section["capacity"]):
        raise RegistrationRefused(
            "%s is full: %d of %d seats are taken."
            % (section["course_code"], taken, section["capacity"])
        )


def _save(cursor, student_id, section_id, dropped):
    """Insert the registration, or bring a dropped row back (FR-REG-03)."""
    if dropped is not None:
        cursor.execute(
            "UPDATE registration SET status = 'Registered', registration_date = CURDATE() "
            "WHERE registration_id = %s",
            (dropped["registration_id"],),
        )
        return
    cursor.execute(
        "INSERT INTO registration (student_id, section_id, registration_date, status) "
        "VALUES (%s, %s, CURDATE(), 'Registered')",
        (student_id, section_id),
    )

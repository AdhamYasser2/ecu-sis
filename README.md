# ECU Student Information System

A web-based student information system for the Egyptian Chinese University, built for Software Engineering (CSC3201), Phase 2. Students register for sections, follow their grades and pay their fees; instructors open their sections and enter grades; administrators see the whole institution on one dashboard. The system is a Flask application over a MySQL database, with server-rendered pages and no ORM.

![Admin dashboard](docs/screenshots/02-admin-dashboard.png)

## Features

### Authentication and roles

- One login form for all three roles, using the university email address and a password.
- Passwords are stored as PBKDF2-SHA256 hashes and checked with werkzeug's `check_password_hash`, so no plain password is ever stored or compared.
- Five failed attempts in a row lock the account for fifteen minutes. The counter and the lock are the `failed_attempts` and `locked_until` columns; a locked account is refused even with the right password, and a successful sign-in clears both. The two numbers are `LOGIN_MAX_FAILED_ATTEMPTS` and `LOGIN_LOCKOUT_MINUTES` in `config.py`.
- After signing in, the role decides where the user lands: a student on their profile, an instructor on their sections, an admin on the dashboard.
- The session holds the user id, the role and the display name; signing out clears all of it.
- A session that sits idle for longer than the `session_timeout_minutes` setting (30 minutes in the seed) is signed out on the next request, and the page the user was opening is remembered so the next sign-in lands there instead of the home page.
- Every page sits behind one guard (`login_required`) and, where the role matters, a second one (`role_required`). A student who types an admin address gets the 403 page rather than the admin screen.
- The navigation is built from the role, so a student never sees a link they cannot use.

### Students

- A student opens their own record: name, id, department, level, phone, and the courses they are registered in.
- An instructor sees only the students registered in the sections they teach, not the whole student body.
- An admin sees the full list and can open any student.
- An account with no linked student record is told so instead of being shown an empty page.

### Courses, sections and registration

- The catalog lists the courses of the current semester with code, name, credit hours and department.
- Opening a course shows its prerequisites and every section on offer, with instructor, day, start and end time, room, capacity, and the seats already taken.
- A student registers for a section from the course page. Five rules are checked in a fixed order and the first one that fails is the sentence the student reads: the registration period is open, every prerequisite carries a published passing grade, the credit hours stay within `max_credit_hours`, the new section does not clash with one already registered, and the section still has a free seat.
- A registration carries a status of Registered or Dropped, so dropping and registering again works on the same row rather than creating a second one.
- Instructors see the sections they teach; an admin sees the whole catalog.

### Grades and GPA

- An instructor opens one of their own sections and enters a score between 0 and 100 for each registered student.
- A score can be saved as a draft or published. A draft is visible to the instructor and the admin; a student's grades page reads published grades only.
- The letter grade is not hardcoded. It is looked up in `grading_scale`, the table that maps a score band to a letter and to the grade points the GPA uses.
- A student's page lists every published grade with credit hours, letter and points, and computes the credit-weighted GPA from them.
- Every save records who changed the grade (`last_updated_by`) and when (`updated_at`). Changing a grade that is already published also writes an `activity_log` row holding the old value, the new value and the user, so a correction can be explained to the student afterwards. Publishing a draft writes a `PUBLISH` row in the same table, so the moment a grade became visible is in the audit trail too. Taking a published grade back to draft is an admin action only; an instructor who tries it is told the student has already seen the grade, and the admin who does it is told the same thing with the date it was published.
- An admin sees every grade in the system, drafts included.

### Finance

- Each student has one invoice per semester, with a total, a remaining balance, a due date, and a status of Unpaid, Partial or Paid.
- The finance page shows a student their invoices and the totals billed, paid and outstanding; an admin sees every invoice in the institution.
- Opening an invoice shows the payments already recorded against it.
- An admin records a payment against an invoice, choosing the amount and the method (Cash, Card or Bank Transfer). The amount has to be above zero and cannot exceed what is still owed.
- Each payment receives a unique receipt reference of the form `RCPT-YYYYMMDD-NNNN`.

### Admin dashboard

- The counts that matter on one screen: students, instructors, courses, sections, registrations, published grades, and drafts still open.
- Money at a glance: total billed and total outstanding across all invoices.
- The latest registrations and the largest outstanding balances, each with a link to the record.

## How the hard parts work

### Registering for a section

The route runs for a student only and resolves the student id from the session rather than from the form, so one student cannot register another. The rules live in `app/courses/services.py` and run inside one transaction, in the order the SRS fixes, stopping at the first failure: the section row is locked with `SELECT ... FOR UPDATE`, the registration period must be open and the clock inside its window, every prerequisite must carry a published passing grade from `grading_scale`, the semester's registered credit hours plus this course must stay within `registration_period.max_credit_hours`, the new section must not overlap a section the student already holds on the same day, and the section must still have a free seat, counted from rows whose status is Registered. Because the lock is held until the commit, two students asking for the last seat are served one after the other and the second is told the section is full, instead of both being written. Registering again for a section that was dropped flips the existing row back to Registered rather than inserting a second one, and the unique key on `(student_id, section_id)` keeps that row impossible to duplicate.

### From draft to published

A grade is stored against a registration, not against a student and a course, so a student who repeats a course gets a second grade row and the first one stays on the record. The instructor's save writes the numeric score, asks `grading_scale` for the letter that contains it, and sets the status from the button that was pressed. Publishing stamps `published_at` and leaves `last_updated_by` on the row. The student's query filters on `status = 'Published'`, which is the whole reason a draft cannot leak: the page has no branch that shows an unpublished grade, it simply never selects one. Because the letter and the points are read from `grading_scale` at save time, editing a band in that table changes how the next score is graded without touching code.

### A payment that cannot half-apply

Recording a payment touches two rows: a new `payment` row and the `invoice` row whose balance must fall by the same amount. Both statements run inside one transaction, through the `transaction()` helper in `app/db.py`, which commits only if both succeed and rolls back if either raises. The new balance is computed before the transaction, the status is recomputed from it (Paid at zero, Partial above it), and the receipt reference is generated from the date and the next sequence number, which `payment.reference_no` keeps unique. If the invoice update failed, the payment row would not survive on its own.

## Architecture

The application is a single Flask package with an application factory. `create_app()` in `app/__init__.py` loads the configuration, registers the database hooks, registers the six blueprints, attaches the error handlers and injects the current user into every template. Nothing else in the project creates the app, so the wiring is in one readable place.

The system follows MVC, and the mapping to files is direct:

| Layer | Where it lives |
| --- | --- |
| Model | the 16 tables in `database/schema.sql` |
| Controller | the `routes.py` of each blueprint: `auth`, `students`, `courses`, `grades`, `finance`, `admin` |
| Service | `app/courses/services.py`: the registration rules that have to run in one transaction |
| View | the Jinja2 templates under `app/templates/`, one folder per module, sharing `layout.html` |

One blueprint per module means a module can be read, changed or removed without opening another module's folder, and each blueprint has its own URL prefix (`/auth`, `/students`, `/courses`, `/grades`, `/finance`, `/admin`).

There is no ORM. Every statement is SQL written in the route that needs it, and all of it goes through a small set of helpers in `app/db.py`: one MySQL connection per request, opened on first use and closed at the end of the request, plus `query_all`, `query_one`, `execute` and a `transaction()` context manager for the two places where more than one write must land together. Access control is not repeated in each route either: it lives in `app/security.py`, which reads the session and exposes `login_required` and `role_required` as decorators.

## Database

Sixteen tables in MySQL 8, created and seeded by `database/schema.sql`.

| Table | Purpose |
| --- | --- |
| `role` | The three roles the system knows: Student, Instructor, Admin |
| `user` | Login accounts: email, password hash, role, active flag, failed-attempt and lockout columns |
| `student` | The student profile: name, department, academic level, contact details |
| `instructor` | The instructor profile: name, department, office |
| `course` | A catalog entry: code, name, credit hours, department |
| `course_prerequisite` | Which courses must be passed before another course |
| `semester` | A named term in an academic year |
| `section` | One class group of a course: instructor, day, start and end time, room, capacity |
| `registration` | One student in one section, with status Registered or Dropped |
| `grade` | The score, the letter, the draft or published state, and who last changed it |
| `invoice` | One bill per student per semester, with the balance and the due date |
| `payment` | One payment against an invoice, with a unique receipt reference |
| `grading_scale` | Score bands mapped to letter grades and grade points |
| `system_setting` | Key and value settings, such as the repeat policy and the session timeout |
| `registration_period` | When registration and add/drop open and close, and the credit-hour limit |
| `activity_log` | An audit trail of who changed which record, with the old and the new value |

The 16 tables are the 11 from the Phase 1 ERD plus five added in Phase 2 to close the gaps found in that design: `instructor` (the ERD had no instructor entity), `grading_scale` (so a letter grade is data, not code), `system_setting`, `registration_period` (so registration can be opened and closed by an admin) and `activity_log`.

## Tech stack

- Python 3 and Flask 3, with Jinja2 templates
- MySQL 8, reached through PyMySQL, with no ORM and no migration framework
- Werkzeug's security helpers for password hashing and verification
- Bootstrap 5.3 from a CDN, plus one small stylesheet of overrides
- Plain HTML, CSS and server-side rendering, with no front-end build step

## Screenshots

| Screen | File |
| --- | --- |
| Sign in | `docs/screenshots/01-login.png` |
| Grade entry, instructor view | `docs/screenshots/03-grades.png` |
| Entering a score | `docs/screenshots/04-grade-entry.png` |
| Students, admin view | `docs/screenshots/05-students.png` |
| Invoice and payments | `docs/screenshots/06-invoice.png` |

## Getting started

You need Python 3.9 or newer and a running MySQL 8 server.

```
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env            # then edit the database settings
mysql -u root -p < database/schema.sql

python run.py
```

`database/schema.sql` creates the `sis` database, drops and recreates every table and inserts the seed data. Running it again resets the data, so run it when you are happy to lose what is there.

`run.py` starts the development server and prints the address to open in a browser. It uses the Flask default port; if that port is already taken, change the port in `run.py`. The database settings are read from `.env`, which `config.py` loads itself, so `python-dotenv` is not required.

If the MySQL account has a password, PyMySQL also needs the `cryptography` package to authenticate against MySQL 8's default plugin:

```
pip install cryptography
```

## Demo accounts

All four seeded accounts use the password `Passw0rd!`.

| Email | Role | Opens |
| --- | --- | --- |
| `admin@ecu.edu.eg` | Admin | Dashboard, every student, course, grade and invoice |
| `sara.hassan@ecu.edu.eg` | Instructor | Her sections and grade entry |
| `adham.yasser@student.ecu.edu.eg` | Student | Own profile, catalog, registrations, grades, fees |
| `nour.adel@student.ecu.edu.eg` | Student | The same, for a second student |

## Project structure

```
ecu-sis/
├── app/
│   ├── __init__.py        application factory: config, database, blueprints, error pages
│   ├── db.py              one MySQL connection per request, query helpers, transaction block
│   ├── security.py        who is logged in, login_required, role_required
│   ├── auth/              login, logout, the landing page per role
│   ├── students/          student list, profile and academic record
│   ├── courses/           catalog, course detail, registration; services.py holds the five checks
│   ├── grades/            grade entry, draft and publish, student grades and GPA
│   ├── finance/           invoices, payments, receipt references
│   ├── admin/             dashboard
│   ├── templates/         Jinja2 pages, one folder per module, shared layout
│   └── static/            stylesheet
├── database/
│   └── schema.sql         16 tables, seed data, sanity queries
├── docs/
│   └── screenshots/       the screens shown above
├── config.py              settings read from .env
├── requirements.txt       Flask and PyMySQL
└── run.py                 starts the development server
```

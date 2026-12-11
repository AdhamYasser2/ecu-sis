# ECU SIS: skeleton

Flask + MySQL + plain HTML/CSS/JS. No ORM, no migrations, no Docker. Every file
here is short enough to read in one sitting.

## Run it on macOS

```
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
mysql -u root < database/schema.sql
python run.py
```

Then open http://127.0.0.1:5000

`schema.sql` creates the `sis` database and seeds it. Running it again drops and
recreates every table, so only run it when you are happy to lose the data.

## What is in here

| File | What it does |
| --- | --- |
| `config.py` | Reads `.env` and exposes the settings to Flask |
| `app/__init__.py` | The app factory: config, database, blueprints, error pages |
| `app/db.py` | One MySQL connection per request, plus query helpers and a transaction block |
| `app/activity.py` | Writes to the schema's `activity_log` table |
| `app/security.py` | Who is logged in, and the role guard used by every protected page |
| `app/<module>/` | One blueprint per module, each with a placeholder route |
| `app/templates/` | Shared layout, placeholder page, login page, error pages |
| `run.py` | Starts the server |

## The build order

1. Auth and Users: login, lockout, sessions, the role guard in use.
2. Students: profile and academic record.
3. Courses and Registration: catalog, sections, the five checks.
4. Grades and GPA: entry, publish, GPA, transcript.
5. Finance: invoices, payments, receipts.
6. Admin dashboard: periods, CRUD, users, activity log.
7. Front end pass, then deploy and the demo script.

## If the MySQL password is not empty

PyMySQL needs the `cryptography` package to authenticate with MySQL 8's default
`caching_sha2_password` when a password is set. With the local empty root
password it is not needed. If you set one later:

```
pip install cryptography
```

## One harmless warning

Flask prints "There are .env files present. Install python-dotenv to use them"
when it sees `.env`. Ignore it. `config.py` reads the file itself, so
python-dotenv is not installed and not needed.

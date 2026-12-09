-- ============================================================================
-- ECU Student Information System (SIS) - database schema
-- Software Engineering, CSC3201, Phase 2
-- Stack: Flask (Python) + MySQL 8 + HTML/CSS/JS
--
-- HOW TO RUN (from the project root, the ecu-sis folder):
--     mysql -u root -p < database/schema.sql
--
-- What this script does:
--   1. creates the database `sis` if it is missing and selects it
--   2. drops and recreates every table of the project
--   3. inserts a small seed so every module has data to show
--
-- WARNING: step 2 deletes the data in these tables. Run it once to set up,
-- and again only when you are happy to lose what is in the database.
--
-- Tables: the 11 from the Phase 1 ERD
--     role, user, student, course, course_prerequisite, semester, section,
--     registration, grade, invoice, payment
-- plus 5 that close the ERD gaps listed in the Phase 2 plan
--     instructor, grading_scale, system_setting, registration_period,
--     activity_log
--
-- Table and column names are lowercase snake_case on purpose: macOS MySQL
-- compares table names without case, a Linux server does not, so lowercase
-- is the only spelling that works on both.
-- `user` is a MySQL keyword, so it is written with backticks everywhere.
-- Write it as `user` in your own queries too.
--
-- Seeded logins (all of them use the password: Passw0rd!)
--     admin@ecu.edu.eg            admin      -> admin dashboard
--     sara.hassan@ecu.edu.eg      instructor -> grade entry
--     adham.yasser@student.ecu.edu.eg   student
--     nour.adel@student.ecu.edu.eg      student
-- The hash below is a real PBKDF2-SHA256 hash, so werkzeug's
-- check_password_hash() verifies it as-is. Generate your own with
-- werkzeug.security.generate_password_hash() when you add users.
-- ============================================================================

CREATE DATABASE IF NOT EXISTS sis
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE sis;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS activity_log, payment, invoice, grade, registration,
  section, course_prerequisite, course, instructor, student, `user`, role,
  registration_period, semester, grading_scale, system_setting;
SET FOREIGN_KEY_CHECKS = 1;

-- ----------------------------------------------------------------------------
-- 1. role
-- ----------------------------------------------------------------------------
CREATE TABLE role (
  role_id   INT AUTO_INCREMENT PRIMARY KEY,
  role_name VARCHAR(50) NOT NULL,
  UNIQUE KEY uq_role_name (role_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 2. user  (login accounts only; the person's details live in student /
--    instructor, so a name is stored once, where the profile is)
-- ----------------------------------------------------------------------------
CREATE TABLE `user` (
  user_id         INT AUTO_INCREMENT PRIMARY KEY,
  email           VARCHAR(100) NOT NULL,
  password        VARCHAR(255) NOT NULL,          -- salted hash, never plain text
  role_id         INT NOT NULL,
  is_active       TINYINT(1) NOT NULL DEFAULT 1,  -- 0 blocks the account
  failed_attempts INT NOT NULL DEFAULT 0,
  locked_until    DATETIME NULL,
  reset_token     VARCHAR(255) NULL,
  reset_expires   DATETIME NULL,
  created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_user_email (email),
  CONSTRAINT fk_user_role FOREIGN KEY (role_id) REFERENCES role (role_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 3. student
-- ----------------------------------------------------------------------------
CREATE TABLE student (
  student_id     INT AUTO_INCREMENT PRIMARY KEY,
  user_id        INT NOT NULL,
  full_name      VARCHAR(100) NOT NULL,
  department     VARCHAR(100) NOT NULL,
  academic_level VARCHAR(30) NOT NULL,
  phone          VARCHAR(20) NULL,
  address        VARCHAR(255) NULL,
  personal_email VARCHAR(100) NULL,
  created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_student_user (user_id),
  CONSTRAINT fk_student_user FOREIGN KEY (user_id) REFERENCES `user` (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 4. instructor  (new: the ERD had no instructor, but the instructor enters
--    grades and every section needs one)
-- ----------------------------------------------------------------------------
CREATE TABLE instructor (
  instructor_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id       INT NOT NULL,
  full_name     VARCHAR(100) NOT NULL,
  department    VARCHAR(100) NOT NULL,
  office        VARCHAR(30) NULL,
  UNIQUE KEY uq_instructor_user (user_id),
  CONSTRAINT fk_instructor_user FOREIGN KEY (user_id) REFERENCES `user` (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 5. course
-- ----------------------------------------------------------------------------
CREATE TABLE course (
  course_id    INT AUTO_INCREMENT PRIMARY KEY,
  course_code  VARCHAR(10) NOT NULL,              -- e.g. CS201
  course_name  VARCHAR(100) NOT NULL,
  credit_hours INT NOT NULL,
  department   VARCHAR(100) NOT NULL,
  UNIQUE KEY uq_course_code (course_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 6. course_prerequisite
-- ----------------------------------------------------------------------------
CREATE TABLE course_prerequisite (
  prerequisite_id        INT AUTO_INCREMENT PRIMARY KEY,
  course_id              INT NOT NULL,
  prerequisite_course_id INT NOT NULL,
  UNIQUE KEY uq_prerequisite (course_id, prerequisite_course_id),
  CONSTRAINT fk_prereq_course FOREIGN KEY (course_id)
    REFERENCES course (course_id),
  CONSTRAINT fk_prereq_required FOREIGN KEY (prerequisite_course_id)
    REFERENCES course (course_id),
  CONSTRAINT chk_prerequisite_not_self CHECK (course_id <> prerequisite_course_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 7. semester
-- ----------------------------------------------------------------------------
CREATE TABLE semester (
  semester_id   INT AUTO_INCREMENT PRIMARY KEY,
  semester_name VARCHAR(30) NOT NULL,             -- Fall, Spring, Summer
  academic_year VARCHAR(9) NOT NULL,              -- 2026/2027
  UNIQUE KEY uq_semester (semester_name, academic_year)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 8. section  (one class group of a course in a semester)
--    day_of_week / start_time / end_time / room make the timetable and the
--    timetable-conflict check possible. instructor_id may stay NULL until an
--    instructor is assigned.
-- ----------------------------------------------------------------------------
CREATE TABLE section (
  section_id     INT AUTO_INCREMENT PRIMARY KEY,
  course_id      INT NOT NULL,
  semester_id    INT NOT NULL,
  instructor_id  INT NULL,
  section_number INT NOT NULL,
  capacity       INT NOT NULL DEFAULT 30,
  day_of_week    ENUM('Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday') NOT NULL,
  start_time     TIME NOT NULL,
  end_time       TIME NOT NULL,
  room           VARCHAR(20) NOT NULL,
  UNIQUE KEY uq_section (course_id, semester_id, section_number),
  CONSTRAINT fk_section_course FOREIGN KEY (course_id) REFERENCES course (course_id),
  CONSTRAINT fk_section_semester FOREIGN KEY (semester_id) REFERENCES semester (semester_id),
  CONSTRAINT fk_section_instructor FOREIGN KEY (instructor_id) REFERENCES instructor (instructor_id),
  CONSTRAINT chk_section_time CHECK (end_time > start_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 9. registration
--    One row per student per section: dropping flips status to 'Dropped' and
--    registering again flips it back, instead of inserting a second row.
--    That is what makes uq_registration the duplicate check.
--    Seat count = COUNT(*) of status = 'Registered' for the section, taken
--    inside the same transaction as the insert (SELECT ... FOR UPDATE on the
--    section row) so two students cannot take the last seat at once.
-- ----------------------------------------------------------------------------
CREATE TABLE registration (
  registration_id   INT AUTO_INCREMENT PRIMARY KEY,
  student_id        INT NOT NULL,
  section_id        INT NOT NULL,
  registration_date DATE NOT NULL,
  status            ENUM('Registered','Dropped') NOT NULL DEFAULT 'Registered',
  UNIQUE KEY uq_registration (student_id, section_id),
  CONSTRAINT fk_registration_student FOREIGN KEY (student_id) REFERENCES student (student_id),
  CONSTRAINT fk_registration_section FOREIGN KEY (section_id) REFERENCES section (section_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 10. grade
--    status + published_at: students see a grade only after it is published.
--    last_updated_by + activity_log record who corrected it and what changed.
--    A withdrawn (W) or incomplete (I) course is stored with letter_grade
--    'W' / 'I' and grade_value NULL: it still shows on the transcript but the
--    GPA leaves it out.
-- ----------------------------------------------------------------------------
CREATE TABLE grade (
  grade_id        INT AUTO_INCREMENT PRIMARY KEY,
  registration_id INT NOT NULL,
  grade_value     DECIMAL(5,2) NULL,              -- NULL for W and I
  letter_grade    CHAR(2) NULL,                   -- filled from grading_scale, or W / I
  status          ENUM('Draft','Published') NOT NULL DEFAULT 'Draft',
  published_at    DATETIME NULL,
  last_updated_by INT NULL,
  updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_grade_registration (registration_id),
  CONSTRAINT fk_grade_registration FOREIGN KEY (registration_id) REFERENCES registration (registration_id),
  CONSTRAINT fk_grade_updated_by FOREIGN KEY (last_updated_by) REFERENCES `user` (user_id),
  CONSTRAINT chk_grade_value CHECK (grade_value >= 0 AND grade_value <= 100)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 11. invoice  (one per student per semester)
-- ----------------------------------------------------------------------------
CREATE TABLE invoice (
  invoice_id        INT AUTO_INCREMENT PRIMARY KEY,
  student_id        INT NOT NULL,
  semester_id       INT NOT NULL,
  total_amount      DECIMAL(10,2) NOT NULL,
  remaining_balance DECIMAL(10,2) NOT NULL,
  due_date          DATE NOT NULL,
  status            ENUM('Unpaid','Partial','Paid') NOT NULL DEFAULT 'Unpaid',
  UNIQUE KEY uq_invoice (student_id, semester_id),
  CONSTRAINT fk_invoice_student FOREIGN KEY (student_id) REFERENCES student (student_id),
  CONSTRAINT fk_invoice_semester FOREIGN KEY (semester_id) REFERENCES semester (semester_id),
  CONSTRAINT chk_invoice_amounts CHECK (total_amount >= 0 AND remaining_balance >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 12. payment
--    reference_no is the receipt number the student sees; it is UNIQUE so no
--    two receipts can ever share one. Only status = 'Completed' rows move the
--    invoice balance.
-- ----------------------------------------------------------------------------
CREATE TABLE payment (
  payment_id     INT AUTO_INCREMENT PRIMARY KEY,
  invoice_id     INT NOT NULL,
  amount         DECIMAL(10,2) NOT NULL,
  payment_date   DATE NOT NULL,
  payment_method VARCHAR(30) NOT NULL,            -- Cash, Card, Bank Transfer
  reference_no   VARCHAR(30) NOT NULL,
  status         ENUM('Pending','Completed','Failed','Refunded') NOT NULL DEFAULT 'Pending',
  recorded_by    INT NULL,                        -- staff member who took a cash payment
  UNIQUE KEY uq_payment_reference (reference_no),
  CONSTRAINT fk_payment_invoice FOREIGN KEY (invoice_id) REFERENCES invoice (invoice_id),
  CONSTRAINT fk_payment_recorded_by FOREIGN KEY (recorded_by) REFERENCES `user` (user_id),
  CONSTRAINT chk_payment_amount CHECK (amount > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 13. grading_scale  (new: the letter grade and the GPA points are data, not
--     hardcoded, so the admin can change the scale without touching code)
-- ----------------------------------------------------------------------------
CREATE TABLE grading_scale (
  scale_id     INT AUTO_INCREMENT PRIMARY KEY,
  letter_grade VARCHAR(3) NOT NULL,
  min_score    DECIMAL(5,2) NOT NULL,
  max_score    DECIMAL(5,2) NOT NULL,
  grade_points DECIMAL(3,2) NOT NULL,             -- used by the GPA calculation
  is_passing   TINYINT(1) NOT NULL DEFAULT 1,
  UNIQUE KEY uq_grading_letter (letter_grade),
  CONSTRAINT chk_grading_range CHECK (min_score <= max_score)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 14. system_setting  (new: key/value settings such as the repeat policy,
--     the session timeout and the minimum credit hours)
-- ----------------------------------------------------------------------------
CREATE TABLE system_setting (
  setting_id    INT AUTO_INCREMENT PRIMARY KEY,
  setting_key   VARCHAR(50) NOT NULL,
  setting_value VARCHAR(255) NOT NULL,
  description   VARCHAR(255) NULL,
  updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_setting_key (setting_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 15. registration_period  (new: the admin opens and closes registration and
--     add/drop, and sets the credit limit for the semester)
-- ----------------------------------------------------------------------------
CREATE TABLE registration_period (
  period_id           INT AUTO_INCREMENT PRIMARY KEY,
  semester_id         INT NOT NULL,
  registration_opens  DATETIME NOT NULL,
  registration_closes DATETIME NOT NULL,
  add_drop_deadline   DATETIME NOT NULL,
  max_credit_hours    INT NOT NULL DEFAULT 18,
  is_open             TINYINT(1) NOT NULL DEFAULT 1,
  UNIQUE KEY uq_period_semester (semester_id),
  CONSTRAINT fk_period_semester FOREIGN KEY (semester_id) REFERENCES semester (semester_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 16. activity_log  (new: who changed what, needed for grade corrections and
--     for the admin dashboard)
-- ----------------------------------------------------------------------------
CREATE TABLE activity_log (
  log_id     INT AUTO_INCREMENT PRIMARY KEY,
  user_id    INT NULL,                            -- NULL for system actions
  action     VARCHAR(50) NOT NULL,                -- CREATE, UPDATE, DELETE, LOGIN, PUBLISH
  table_name VARCHAR(50) NOT NULL,
  record_id  INT NULL,
  old_value  TEXT NULL,
  new_value  TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_activity_created (created_at),
  CONSTRAINT fk_activity_user FOREIGN KEY (user_id) REFERENCES `user` (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- SEED DATA
-- Small but complete: every module has something to show on day one.
-- ============================================================================

-- Roles ---------------------------------------------------------------------
INSERT INTO role (role_id, role_name) VALUES
  (1, 'Student'),
  (2, 'Instructor'),
  (3, 'Admin');

-- Users ---------------------------------------------------------------------
-- password for all four = Passw0rd!
INSERT INTO `user` (user_id, email, password, role_id) VALUES
  (1, 'admin@ecu.edu.eg', 'pbkdf2:sha256:600000$sis2026seedsalt$5fed00f83ee181dd43f4f06e767d5da12f2b53aa84ca132323d5671550ba0334', 3),
  (2, 'sara.hassan@ecu.edu.eg', 'pbkdf2:sha256:600000$sis2026seedsalt$5fed00f83ee181dd43f4f06e767d5da12f2b53aa84ca132323d5671550ba0334', 2),
  (3, 'adham.yasser@student.ecu.edu.eg', 'pbkdf2:sha256:600000$sis2026seedsalt$5fed00f83ee181dd43f4f06e767d5da12f2b53aa84ca132323d5671550ba0334', 1),
  (4, 'nour.adel@student.ecu.edu.eg', 'pbkdf2:sha256:600000$sis2026seedsalt$5fed00f83ee181dd43f4f06e767d5da12f2b53aa84ca132323d5671550ba0334', 1);

-- Students ------------------------------------------------------------------
INSERT INTO student (student_id, user_id, full_name, department, academic_level, phone, address, personal_email) VALUES
  (1, 3, 'Adham Yasser', 'Computer Science', 'Level 3', '01021999973', 'Nasr City, Cairo', 'adham.personal@example.com'),
  (2, 4, 'Nour Adel', 'Computer Science', 'Level 3', '01000000002', 'Maadi, Cairo', 'nour.personal@example.com');

-- Instructors ---------------------------------------------------------------
INSERT INTO instructor (instructor_id, user_id, full_name, department, office) VALUES
  (1, 2, 'Dr. Sara Hassan', 'Computer Science', 'B-214');

-- Semesters -----------------------------------------------------------------
INSERT INTO semester (semester_id, semester_name, academic_year) VALUES
  (1, 'Fall', '2026/2027'),
  (2, 'Spring', '2025/2026');

-- Courses -------------------------------------------------------------------
INSERT INTO course (course_id, course_code, course_name, credit_hours, department) VALUES
  (1, 'CS201', 'Data Structures', 3, 'Computer Science'),
  (2, 'CS202', 'Database Systems', 3, 'Computer Science'),
  (3, 'CS301', 'Software Engineering', 3, 'Computer Science'),
  (4, 'MA201', 'Linear Algebra', 3, 'Mathematics');

-- Prerequisites -------------------------------------------------------------
-- CS202 needs CS201, CS301 needs CS201
INSERT INTO course_prerequisite (prerequisite_id, course_id, prerequisite_course_id) VALUES
  (1, 2, 1),
  (2, 3, 1);

-- Sections ------------------------------------------------------------------
-- 1 to 3 are in the current semester, 4 is last semester (for the transcript)
INSERT INTO section (section_id, course_id, semester_id, instructor_id, section_number, capacity, day_of_week, start_time, end_time, room) VALUES
  (1, 3, 1, 1, 1, 30, 'Monday',    '09:00:00', '10:30:00', 'B-101'),
  (2, 2, 1, 1, 1, 25, 'Wednesday', '11:00:00', '12:30:00', 'B-102'),
  (3, 4, 1, 1, 1, 40, 'Thursday',  '13:00:00', '14:30:00', 'A-201'),
  (4, 1, 2, 1, 1, 30, 'Tuesday',   '09:00:00', '10:30:00', 'B-101');

-- Registrations -------------------------------------------------------------
INSERT INTO registration (registration_id, student_id, section_id, registration_date, status) VALUES
  (1, 1, 4, '2026-02-10', 'Registered'),   -- last semester, has a published grade
  (2, 1, 1, '2026-09-20', 'Registered'),   -- current, grade is still a draft
  (3, 1, 2, '2026-09-20', 'Registered'),   -- current, no grade yet
  (4, 2, 1, '2026-09-21', 'Registered');   -- current, no grade yet

-- Grades --------------------------------------------------------------------
INSERT INTO grade (grade_id, registration_id, grade_value, letter_grade, status, published_at, last_updated_by) VALUES
  (1, 1, 88.50, 'A-', 'Published', '2026-06-20 12:00:00', 2),
  (2, 2, 75.00, NULL, 'Draft', NULL, 2);

-- Invoices ------------------------------------------------------------------
INSERT INTO invoice (invoice_id, student_id, semester_id, total_amount, remaining_balance, due_date, status) VALUES
  (1, 1, 1, 18000.00, 12000.00, '2026-12-31', 'Partial'),
  (2, 1, 2, 15000.00,     0.00, '2026-03-31', 'Paid'),
  (3, 2, 1, 18000.00, 18000.00, '2026-12-31', 'Unpaid');

-- Payments ------------------------------------------------------------------
INSERT INTO payment (payment_id, invoice_id, amount, payment_date, payment_method, reference_no, status, recorded_by) VALUES
  (1, 1,  6000.00, '2026-10-05', 'Bank Transfer', 'RCPT-20261005-0001', 'Completed', NULL),
  (2, 2, 15000.00, '2026-03-02', 'Cash',          'RCPT-20260302-0001', 'Completed', 1);

-- Grading scale -------------------------------------------------------------
INSERT INTO grading_scale (scale_id, letter_grade, min_score, max_score, grade_points, is_passing) VALUES
  (1, 'A',  90.00, 100.00, 4.00, 1),
  (2, 'A-', 85.00,  89.99, 3.70, 1),
  (3, 'B+', 80.00,  84.99, 3.30, 1),
  (4, 'B',  75.00,  79.99, 3.00, 1),
  (5, 'B-', 70.00,  74.99, 2.70, 1),
  (6, 'C+', 65.00,  69.99, 2.30, 1),
  (7, 'C',  60.00,  64.99, 2.00, 1),
  (8, 'F',   0.00,  59.99, 0.00, 0);

-- System settings -----------------------------------------------------------
INSERT INTO system_setting (setting_id, setting_key, setting_value, description) VALUES
  (1, 'university_name',       'Egyptian Chinese University', 'Printed on transcripts and receipts'),
  (2, 'repeat_policy',         'Highest grade counts in the GPA', 'Applied when a course is repeated'),
  (3, 'min_credit_hours',      '12', 'Below this the drop confirmation warns the student'),
  (4, 'session_timeout_minutes', '30', 'Idle minutes before the session expires');

-- Registration period -------------------------------------------------------
-- Seeded open and with a closing date in the future so the registration
-- module can be demonstrated. The admin dashboard is what closes it.
INSERT INTO registration_period (period_id, semester_id, registration_opens, registration_closes, add_drop_deadline, max_credit_hours, is_open) VALUES
  (1, 1, '2026-09-01 08:00:00', '2026-12-31 23:59:59', '2027-01-15 23:59:59', 18, 1);

-- Activity log --------------------------------------------------------------
INSERT INTO activity_log (log_id, user_id, action, table_name, record_id, old_value, new_value, created_at) VALUES
  (1, 1, 'CREATE',  'section', 1, NULL, 'CS301 section 1, Monday 09:00, room B-101', '2026-09-15 10:12:00'),
  (2, 2, 'PUBLISH', 'grade',   1, 'Draft: 88.50', 'Published: A-', '2026-06-20 12:00:00');

-- ============================================================================
-- Sanity check: run these three after the import. They should print 16 tables
-- and the row counts above.
-- ============================================================================
SELECT COUNT(*) AS tables_created FROM information_schema.tables WHERE table_schema = 'sis';
SELECT 'students' AS what, COUNT(*) AS rows_inserted FROM student
UNION ALL SELECT 'sections', COUNT(*) FROM section
UNION ALL SELECT 'registrations', COUNT(*) FROM registration
UNION ALL SELECT 'invoices', COUNT(*) FROM invoice;
SELECT email, role_id FROM `user` ORDER BY user_id;

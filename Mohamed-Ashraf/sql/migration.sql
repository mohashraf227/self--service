-- MIGRATION for an existing database. This is the only SQL file to run on it.
-- Safe to run more than once. It never drops, recreates or deletes anything:
--   * CREATE TABLE IF NOT EXISTS adds only tables that are missing,
--   * ALTER TABLE ... ADD COLUMN IF NOT EXISTS adds only columns that are missing.
-- Needs MariaDB 10.0.2 or newer (XAMPP, phpMyAdmin). MySQL 8 does not accept
-- IF NOT EXISTS on ADD COLUMN.
-- Needs these to exist already, with these names: users(user_id), students(user_id),
-- admins(user_id), courses(course_id), sections(section_id).
-- Old tables that are no longer used (for example completed_courses) are left alone.

-- 1. New columns on existing tables (all nullable or with a default).
ALTER TABLE users
    ADD COLUMN IF NOT EXISTS must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS status ENUM('active', 'inactive') NOT NULL DEFAULT 'active',
    ADD COLUMN IF NOT EXISTS failed_login_attempts INT NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS locked_until DATETIME NULL,
    ADD COLUMN IF NOT EXISTS temp_password_expires_at DATETIME NULL;

ALTER TABLE courses
    ADD COLUMN IF NOT EXISTS department VARCHAR(100) NULL;

ALTER TABLE students
    ADD COLUMN IF NOT EXISTS phone VARCHAR(20) NULL;

-- 2. Advisors (needed before students.advisor_id can point at them).
CREATE TABLE IF NOT EXISTS advisors (
    user_id INT PRIMARY KEY,
    advisor_id VARCHAR(20) NOT NULL UNIQUE,
    department VARCHAR(100) NULL,
    FOREIGN KEY (user_id) REFERENCES users(user_id)
);

ALTER TABLE students
    ADD COLUMN IF NOT EXISTS advisor_id INT NULL,
    ADD FOREIGN KEY IF NOT EXISTS fk_students_advisor (advisor_id) REFERENCES advisors(user_id);

-- 3. Password reset requests: created if missing, then the university_id column.
CREATE TABLE IF NOT EXISTS password_reset_requests (
    request_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    admin_id INT NULL,
    request_date DATE NOT NULL,
    status VARCHAR(10) NOT NULL DEFAULT 'Pending',
    FOREIGN KEY (student_id) REFERENCES students(user_id),
    FOREIGN KEY (admin_id) REFERENCES admins(user_id)
);

ALTER TABLE password_reset_requests
    ADD COLUMN IF NOT EXISTS university_id VARCHAR(20) NULL;

-- 4. Tables the application needs that may be missing.
-- GPA and degree progress. One row per attempt of a course, so a retake is a new row
-- and the attempt with the latest semester_start wins. Not in the first Design
-- Document (which had completed_courses); this replaces it.
CREATE TABLE IF NOT EXISTS enrollments (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    course_id INT NOT NULL,
    semester VARCHAR(20) NOT NULL,
    semester_start DATE NOT NULL,
    grade VARCHAR(3) NULL,
    status ENUM('completed', 'in_progress', 'transferred',
                'dropped', 'withdrawn', 'cancelled', 'rejected') NOT NULL,
    is_transferred BOOLEAN NOT NULL DEFAULT FALSE,
    FOREIGN KEY (user_id) REFERENCES users(user_id),
    FOREIGN KEY (course_id) REFERENCES courses(course_id)
);

-- The courses a student has to finish. A course not listed here is an elective.
CREATE TABLE IF NOT EXISTS degree_plan_courses (
    id INT AUTO_INCREMENT PRIMARY KEY,
    course_id INT NOT NULL UNIQUE,
    FOREIGN KEY (course_id) REFERENCES courses(course_id)
);


-- Doctor and TA roles. A user's role is the table that holds the user_id.
-- The new roles, one row per user of that role.
CREATE TABLE IF NOT EXISTS doctors (
    user_id INT NOT NULL PRIMARY KEY,
    FOREIGN KEY (user_id) REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS tas (
    user_id INT NOT NULL PRIMARY KEY,
    ta_id VARCHAR(20) NOT NULL,
    CONSTRAINT uq_tas_ta_id UNIQUE (ta_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id)
);

-- tas.ta_id for a tas table made by an earlier version of this file (no-op otherwise).
-- Rows that already exist get the temporary ID TA<user_id>, so the column can be
-- NOT NULL UNIQUE. Change those IDs by hand if they should be something else.
ALTER TABLE tas ADD COLUMN IF NOT EXISTS ta_id VARCHAR(20) NULL;
UPDATE tas SET ta_id = CONCAT('TA', user_id) WHERE ta_id IS NULL;
ALTER TABLE tas MODIFY ta_id VARCHAR(20) NOT NULL;
ALTER TABLE tas ADD UNIQUE IF NOT EXISTS uq_tas_ta_id (ta_id);

-- Which doctor teaches each course (one doctor per course).
--    The foreign key to doctors replaces the old role trigger: only a row of
--    doctors can be linked to a course.
CREATE TABLE IF NOT EXISTS course_doctors (
    course_id INT NOT NULL PRIMARY KEY,
    doctor_id INT NOT NULL,
    FOREIGN KEY (course_id) REFERENCES courses(course_id),
    FOREIGN KEY (doctor_id) REFERENCES doctors(user_id)
);

-- Course requests sent by TAs. Only the doctor of the course decides them.
--    The foreign key to tas replaces the old role trigger: only a row of tas can request.
CREATE TABLE IF NOT EXISTS ta_course_requests (
    request_id INT AUTO_INCREMENT PRIMARY KEY,
    ta_id INT NOT NULL,
    course_id INT NOT NULL,
    status ENUM('pending', 'accepted', 'rejected') NOT NULL DEFAULT 'pending',
    requested_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (ta_id, course_id),
    FOREIGN KEY (ta_id) REFERENCES tas(user_id),
    FOREIGN KEY (course_id) REFERENCES courses(course_id)
);

-- Override requests: a student asks an advisor to bypass a prerequisite or credit-limit block.
-- Status is Pending, Approved, Rejected or Expired. The row is the log of the decision.
CREATE TABLE IF NOT EXISTS override_requests (
    request_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    section_id INT NOT NULL,
    advisor_id INT NULL,
    rule_type ENUM('prerequisite', 'credit_limit') NOT NULL,
    reason TEXT NOT NULL,
    status VARCHAR(10) NOT NULL DEFAULT 'Pending',
    request_date DATE NOT NULL,
    decision_date DATE NULL,
    FOREIGN KEY (student_id) REFERENCES students(user_id),
    FOREIGN KEY (section_id) REFERENCES sections(section_id),
    FOREIGN KEY (advisor_id) REFERENCES advisors(user_id)
);

-- Course grades. A course is out of 100: coursework (max 60, entered by a TA) plus final (max 40,
-- entered by the doctor). total = coursework + final. The doctor then picks the letter and submits,
-- which locks the row. Who entered what, and when, is kept in the *_by and *_at columns.
-- A student reads coursework and letter_grade only, never final_score or total.
CREATE TABLE IF NOT EXISTS course_grades (
    grade_id INT AUTO_INCREMENT PRIMARY KEY,
    course_id INT NOT NULL,
    student_id INT NOT NULL,
    semester VARCHAR(20) NOT NULL,
    coursework DECIMAL(5,2) NULL,
    final_score DECIMAL(5,2) NULL,
    total DECIMAL(5,2) NULL,
    letter_grade VARCHAR(3) NULL,
    coursework_by INT NULL,
    coursework_at DATETIME NULL,
    final_by INT NULL,
    final_at DATETIME NULL,
    submitted_by INT NULL,
    submitted_at DATETIME NULL,
    UNIQUE (course_id, student_id, semester),
    CONSTRAINT chk_coursework CHECK (coursework IS NULL OR (coursework >= 0 AND coursework <= 60)),
    CONSTRAINT chk_final CHECK (final_score IS NULL OR (final_score >= 0 AND final_score <= 40)),
    FOREIGN KEY (course_id) REFERENCES courses(course_id),
    FOREIGN KEY (student_id) REFERENCES students(user_id),
    FOREIGN KEY (coursework_by) REFERENCES tas(user_id),
    FOREIGN KEY (final_by) REFERENCES doctors(user_id),
    FOREIGN KEY (submitted_by) REFERENCES doctors(user_id)
);

-- Curriculum columns on courses: lecture and practical hours, the completed-credit rule
-- (Internship 80, Senior Project 1 92) and a free-text prerequisite note (shown, not enforced).
ALTER TABLE courses ADD COLUMN IF NOT EXISTS lecture_hours TINYINT NULL;
ALTER TABLE courses ADD COLUMN IF NOT EXISTS practical_hours TINYINT NULL;
ALTER TABLE courses ADD COLUMN IF NOT EXISTS min_completed_credits INT NULL;
ALTER TABLE courses ADD COLUMN IF NOT EXISTS prerequisite_note VARCHAR(255) NULL;

-- Registration period of a semester (FR-07). DATETIME so it closes to the second.
CREATE TABLE IF NOT EXISTS registration_periods (
    period_id INT AUTO_INCREMENT PRIMARY KEY,
    semester VARCHAR(20) NOT NULL UNIQUE,
    start_at DATETIME NOT NULL,
    end_at DATETIME NOT NULL
);

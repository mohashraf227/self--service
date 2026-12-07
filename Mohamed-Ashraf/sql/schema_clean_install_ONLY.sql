-- CLEAN INSTALL ONLY. Creates every table from scratch.
-- Do NOT run this on a database that already has users, students, admins or courses.
-- For an existing database run migration_ta_doctor.sql instead.

CREATE TABLE users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
    status ENUM('active', 'inactive') NOT NULL DEFAULT 'active',
    failed_login_attempts INT NOT NULL DEFAULT 0,
    locked_until DATETIME NULL,
    temp_password_expires_at DATETIME NULL
);

CREATE TABLE advisors (
    user_id INT PRIMARY KEY,
    advisor_id VARCHAR(20) NOT NULL UNIQUE,
    department VARCHAR(100) NULL,
    FOREIGN KEY (user_id) REFERENCES users(user_id)
);

CREATE TABLE students (
    user_id INT PRIMARY KEY,
    student_id VARCHAR(20) NOT NULL UNIQUE,
    major VARCHAR(100) NOT NULL,
    level INT NOT NULL,
    phone VARCHAR(20) NULL,
    advisor_id INT NULL,
    FOREIGN KEY (user_id) REFERENCES users(user_id),
    FOREIGN KEY (advisor_id) REFERENCES advisors(user_id)
);

CREATE TABLE admins (
    user_id INT PRIMARY KEY,
    admin_id VARCHAR(20) NOT NULL UNIQUE,
    FOREIGN KEY (user_id) REFERENCES users(user_id)
);

CREATE TABLE courses (
    course_id INT AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(20) NOT NULL UNIQUE,
    name VARCHAR(150) NOT NULL,
    credits INT NOT NULL,
    department VARCHAR(100) NULL,
    description TEXT NULL,
    lecture_hours TINYINT NULL,
    practical_hours TINYINT NULL,
    min_completed_credits INT NULL,   -- completed credits needed before enrolling
    prerequisite_note VARCHAR(255) NULL   -- shown, not enforced
);

CREATE TABLE course_prerequisites (
    course_id INT NOT NULL,
    prereq_id INT NOT NULL,
    PRIMARY KEY (course_id, prereq_id),
    FOREIGN KEY (course_id) REFERENCES courses(course_id),
    FOREIGN KEY (prereq_id) REFERENCES courses(course_id)
);

CREATE TABLE sections (
    section_id INT AUTO_INCREMENT PRIMARY KEY,
    course_id INT NOT NULL,
    instructor VARCHAR(100) NOT NULL,
    room VARCHAR(30) NOT NULL,
    capacity INT NOT NULL,
    semester VARCHAR(20) NOT NULL,
    FOREIGN KEY (course_id) REFERENCES courses(course_id)
);

CREATE TABLE time_slots (
    slot_id INT AUTO_INCREMENT PRIMARY KEY,
    section_id INT NOT NULL,
    day VARCHAR(10) NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    FOREIGN KEY (section_id) REFERENCES sections(section_id)
);

CREATE TABLE schedules (
    schedule_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    name VARCHAR(100) NOT NULL,
    semester VARCHAR(20) NOT NULL,
    total_credits INT NOT NULL DEFAULT 0,
    FOREIGN KEY (student_id) REFERENCES students(user_id)
);

CREATE TABLE schedule_sections (
    schedule_id INT NOT NULL,
    section_id INT NOT NULL,
    PRIMARY KEY (schedule_id, section_id),
    FOREIGN KEY (schedule_id) REFERENCES schedules(schedule_id),
    FOREIGN KEY (section_id) REFERENCES sections(section_id)
);

-- GPA and degree progress. One row per attempt of a course, so a retake is a new row
-- and the attempt with the latest semester_start wins. Not in the first Design
-- Document (which had completed_courses); this replaces it.
CREATE TABLE enrollments (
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
CREATE TABLE degree_plan_courses (
    id INT AUTO_INCREMENT PRIMARY KEY,
    course_id INT NOT NULL UNIQUE,
    FOREIGN KEY (course_id) REFERENCES courses(course_id)
);

CREATE TABLE password_reset_requests (
    request_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    university_id VARCHAR(20) NULL,
    admin_id INT NULL,
    request_date DATE NOT NULL,
    status VARCHAR(10) NOT NULL DEFAULT 'Pending',  -- Pending or Resolved
    FOREIGN KEY (student_id) REFERENCES students(user_id),
    FOREIGN KEY (admin_id) REFERENCES admins(user_id)
);

-- Doctor and TA roles. A user's role is the table that holds the user_id.
-- The new roles, one row per user of that role.
CREATE TABLE doctors (
    user_id INT NOT NULL PRIMARY KEY,
    FOREIGN KEY (user_id) REFERENCES users(user_id)
);

CREATE TABLE tas (
    user_id INT NOT NULL PRIMARY KEY,
    ta_id VARCHAR(20) NOT NULL UNIQUE,
    FOREIGN KEY (user_id) REFERENCES users(user_id)
);

-- 2. Which doctor teaches each course (one doctor per course).
--    The foreign key to doctors replaces the old role trigger: only a row of
--    doctors can be linked to a course.
CREATE TABLE course_doctors (
    course_id INT NOT NULL PRIMARY KEY,
    doctor_id INT NOT NULL,
    FOREIGN KEY (course_id) REFERENCES courses(course_id),
    FOREIGN KEY (doctor_id) REFERENCES doctors(user_id)
);

-- 3. Course requests sent by TAs. Only the doctor of the course decides them.
--    The foreign key to tas replaces the old role trigger: only a row of tas can request.
CREATE TABLE ta_course_requests (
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
CREATE TABLE override_requests (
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
CREATE TABLE course_grades (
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

-- Registration period of a semester (FR-07). DATETIME so it closes to the second.
CREATE TABLE registration_periods (
    period_id INT AUTO_INCREMENT PRIMARY KEY,
    semester VARCHAR(20) NOT NULL UNIQUE,
    start_at DATETIME NOT NULL,
    end_at DATETIME NOT NULL
);

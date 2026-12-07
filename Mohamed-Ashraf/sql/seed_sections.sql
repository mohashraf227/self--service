-- Shared sample data (Mohamed). Run after the schema and seed_test_data.sql.
-- Safe to run twice (INSERT IGNORE). DEMO course codes and ids from 9001 avoid real rows.

INSERT IGNORE INTO courses (code, name, credits, department, description) VALUES ('DEMO101', 'Programming I', 3, 'Demo', 'Sample course for testing.');
INSERT IGNORE INTO courses (code, name, credits, department, description) VALUES ('DEMO102', 'Programming II', 3, 'Demo', 'Sample course for testing.');
INSERT IGNORE INTO courses (code, name, credits, department, description) VALUES ('DEMO201', 'Data Structures', 3, 'Demo', 'Sample course for testing.');
INSERT IGNORE INTO courses (code, name, credits, department, description) VALUES ('DEMO202', 'Databases', 3, 'Demo', 'Sample course for testing.');
INSERT IGNORE INTO courses (code, name, credits, department, description) VALUES ('DEMO203', 'Computer Graphics', 4, 'Demo', 'Sample course for testing.');
INSERT IGNORE INTO courses (code, name, credits, department, description) VALUES ('DEMO204', 'Discrete Mathematics', 3, 'Demo', 'Sample course for testing.');
INSERT IGNORE INTO courses (code, name, credits, department, description) VALUES ('DEMO205', 'Operating Systems', 3, 'Demo', 'Sample course for testing.');
INSERT IGNORE INTO courses (code, name, credits, department, description) VALUES ('DEMO206', 'Networks', 3, 'Demo', 'Sample course for testing.');

INSERT IGNORE INTO course_prerequisites (course_id, prereq_id) SELECT a.course_id, b.course_id FROM courses a, courses b WHERE a.code = 'DEMO102' AND b.code = 'DEMO101';
INSERT IGNORE INTO course_prerequisites (course_id, prereq_id) SELECT a.course_id, b.course_id FROM courses a, courses b WHERE a.code = 'DEMO201' AND b.code = 'DEMO102';
INSERT IGNORE INTO course_prerequisites (course_id, prereq_id) SELECT a.course_id, b.course_id FROM courses a, courses b WHERE a.code = 'DEMO205' AND b.code = 'DEMO201';

INSERT IGNORE INTO sections (section_id, course_id, instructor, room, capacity, semester) SELECT 9001, course_id, 'Dr. Test One', 'B101', 30, '2026-Fall' FROM courses WHERE code = 'DEMO102';
INSERT IGNORE INTO time_slots (slot_id, section_id, day, start_time, end_time) VALUES (9001, 9001, 'Sunday', '08:30', '10:00');
INSERT IGNORE INTO sections (section_id, course_id, instructor, room, capacity, semester) SELECT 9002, course_id, 'Dr. Test Two', 'B102', 30, '2026-Fall' FROM courses WHERE code = 'DEMO201';
INSERT IGNORE INTO time_slots (slot_id, section_id, day, start_time, end_time) VALUES (9002, 9002, 'Sunday', '10:00', '11:30');
INSERT IGNORE INTO time_slots (slot_id, section_id, day, start_time, end_time) VALUES (9003, 9002, 'Tuesday', '10:00', '11:30');
INSERT IGNORE INTO sections (section_id, course_id, instructor, room, capacity, semester) SELECT 9003, course_id, 'Dr. Salma', 'B103', 2, '2026-Fall' FROM courses WHERE code = 'DEMO202';
INSERT IGNORE INTO time_slots (slot_id, section_id, day, start_time, end_time) VALUES (9004, 9003, 'Sunday', '09:00', '10:30');
INSERT IGNORE INTO sections (section_id, course_id, instructor, room, capacity, semester) SELECT 9004, course_id, 'Dr. Omar', 'LAB1', 25, '2026-Fall' FROM courses WHERE code = 'DEMO203';
INSERT IGNORE INTO time_slots (slot_id, section_id, day, start_time, end_time) VALUES (9005, 9004, 'Monday', '08:30', '10:30');
INSERT IGNORE INTO sections (section_id, course_id, instructor, room, capacity, semester) SELECT 9005, course_id, 'Dr. Hana', 'B101', 40, '2026-Fall' FROM courses WHERE code = 'DEMO204';
INSERT IGNORE INTO time_slots (slot_id, section_id, day, start_time, end_time) VALUES (9006, 9005, 'Wednesday', '12:00', '13:30');
INSERT IGNORE INTO sections (section_id, course_id, instructor, room, capacity, semester) SELECT 9006, course_id, 'Dr. Karim', 'B104', 1, '2026-Fall' FROM courses WHERE code = 'DEMO206';
INSERT IGNORE INTO time_slots (slot_id, section_id, day, start_time, end_time) VALUES (9007, 9006, 'Thursday', '08:30', '10:00');

-- Grades: student1 passed DEMO101 and DEMO102, student2 failed DEMO101.
INSERT IGNORE INTO enrollments (id, user_id, course_id, semester, semester_start, grade, status) SELECT 9001, u.user_id, c.course_id, '2026-Spring', '2026-02-01', 'A', 'completed' FROM users u, courses c WHERE u.email = 'student1@example.com' AND c.code = 'DEMO101';
INSERT IGNORE INTO enrollments (id, user_id, course_id, semester, semester_start, grade, status) SELECT 9002, u.user_id, c.course_id, '2026-Spring', '2026-02-01', 'B', 'completed' FROM users u, courses c WHERE u.email = 'student1@example.com' AND c.code = 'DEMO102';
INSERT IGNORE INTO enrollments (id, user_id, course_id, semester, semester_start, grade, status) SELECT 9003, u.user_id, c.course_id, '2026-Spring', '2026-02-01', 'F', 'completed' FROM users u, courses c WHERE u.email = 'student2@example.com' AND c.code = 'DEMO101';

-- Registration period of the current semester.
INSERT IGNORE INTO registration_periods (semester, start_at, end_at) VALUES ('2026-Fall', '2026-09-01 00:00:00', '2026-12-31 23:59:59');

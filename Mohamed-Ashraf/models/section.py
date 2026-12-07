"""FR-06: sections and their time slots.

One course has one section per semester, because enrollments has no section_id
and seats are counted per course and semester.
"""

from database import open_cursor

_ENROLLED = (
    "(SELECT COUNT(*) FROM enrollments e WHERE e.course_id = s.course_id "
    "AND e.semester = s.semester AND e.status = 'in_progress')"
)
_SELECT = (
    "SELECT s.section_id, s.course_id, s.instructor, s.room, s.capacity, s.semester, "
    "c.code, c.name, " + _ENROLLED + " AS enrolled "
    "FROM sections s JOIN courses c ON c.course_id = s.course_id "
)


def find_slots(section_id):
    """Return the time slots of one section."""
    with open_cursor(dictionary=True) as cursor:
        cursor.execute(
            "SELECT day, start_time, end_time FROM time_slots WHERE section_id = %s "
            "ORDER BY slot_id",
            (section_id,),
        )
        return cursor.fetchall()


def find_sections(semester):
    """Return the sections of a semester, each with a 'slots' list."""
    with open_cursor(dictionary=True) as cursor:
        cursor.execute(_SELECT + "WHERE s.semester = %s ORDER BY c.code", (semester,))
        sections = cursor.fetchall()
        cursor.execute(
            "SELECT t.section_id, t.day, t.start_time, t.end_time FROM time_slots t "
            "JOIN sections s ON s.section_id = t.section_id WHERE s.semester = %s "
            "ORDER BY t.slot_id",
            (semester,),
        )
        slots = cursor.fetchall()
    for section in sections:
        section["slots"] = [t for t in slots if t["section_id"] == section["section_id"]]
    return sections


def find_section(section_id):
    """Return one section with the enrolled count, or None."""
    with open_cursor(dictionary=True) as cursor:
        cursor.execute(_SELECT + "WHERE s.section_id = %s", (section_id,))
        return cursor.fetchone()


def count_course_sections(course_id, semester, exclude_id=0):
    """Count other sections of the same course in the same semester."""
    with open_cursor(dictionary=True) as cursor:
        cursor.execute(
            "SELECT COUNT(*) AS total FROM sections "
            "WHERE course_id = %s AND semester = %s AND section_id <> %s",
            (course_id, semester, exclude_id),
        )
        return cursor.fetchone()["total"]


def find_clash(semester, instructor, room, slots, exclude_id=0):
    """Return the first section using the same instructor or room at an overlapping time.

    slots is a list of (day, start, end). Two times overlap when each starts
    before the other ends, so back-to-back sections are allowed.
    """
    with open_cursor(dictionary=True) as cursor:
        for day, start, end in slots:
            cursor.execute(
                "SELECT c.code, s.instructor, s.room, t.day, "
                "(s.instructor = %s) AS same_instructor "
                "FROM sections s JOIN courses c ON c.course_id = s.course_id "
                "JOIN time_slots t ON t.section_id = s.section_id "
                "WHERE s.semester = %s AND s.section_id <> %s "
                "AND (s.instructor = %s OR s.room = %s) "
                "AND t.day = %s AND t.start_time < %s AND %s < t.end_time LIMIT 1",
                (instructor, semester, exclude_id, instructor, room, day, end, start),
            )
            found = cursor.fetchone()
            if found:
                return found
    return None


def _insert_slots(cursor, section_id, slots):
    for day, start, end in slots:
        cursor.execute(
            "INSERT INTO time_slots (section_id, day, start_time, end_time) "
            "VALUES (%s, %s, %s, %s)",
            (section_id, day, start, end),
        )


def add_section(course_id, instructor, room, capacity, semester, slots):
    """Insert a section and its slots in one transaction. Return section_id."""
    with open_cursor(commit=True) as cursor:
        cursor.execute(
            "INSERT INTO sections (course_id, instructor, room, capacity, semester) "
            "VALUES (%s, %s, %s, %s, %s)",
            (course_id, instructor, room, capacity, semester),
        )
        section_id = cursor.lastrowid
        _insert_slots(cursor, section_id, slots)
        return section_id


def update_section(section_id, course_id, instructor, room, capacity, semester, slots):
    """Save a section and replace its slots in one transaction."""
    with open_cursor(commit=True) as cursor:
        cursor.execute(
            "UPDATE sections SET course_id = %s, instructor = %s, room = %s, capacity = %s, "
            "semester = %s WHERE section_id = %s",
            (course_id, instructor, room, capacity, semester, section_id),
        )
        cursor.execute("DELETE FROM time_slots WHERE section_id = %s", (section_id,))
        _insert_slots(cursor, section_id, slots)


def delete_section(section_id):
    """Delete a section and its slots. A section in use raises IntegrityError.

    Nothing is committed on error, so the slots stay.
    """
    with open_cursor(commit=True) as cursor:
        cursor.execute("DELETE FROM time_slots WHERE section_id = %s", (section_id,))
        cursor.execute("DELETE FROM sections WHERE section_id = %s", (section_id,))

"""FR-05: course prerequisites."""

from database import open_cursor


def find_prerequisites(course_id):
    """Return the prerequisite courses of one course."""
    with open_cursor(dictionary=True) as cursor:
        cursor.execute(
            "SELECT c.course_id, c.code, c.name FROM course_prerequisites p "
            "JOIN courses c ON c.course_id = p.prereq_id "
            "WHERE p.course_id = %s ORDER BY c.code",
            (course_id,),
        )
        return cursor.fetchall()


def find_all_links():
    """Return every (course_id, prereq_id) pair."""
    with open_cursor() as cursor:
        cursor.execute("SELECT course_id, prereq_id FROM course_prerequisites")
        return cursor.fetchall()


def find_cycle_path(course_id, prereq_id):
    """Return the chain that adding prereq_id to course_id would close, or None.

    Walk from the new prerequisite through its own prerequisites. Reaching the
    course means a circle. The result looks like [course, prereq, ..., course].
    """
    needs = {}
    for course, prereq in find_all_links():
        needs.setdefault(course, []).append(prereq)
    waiting = [[prereq_id]]
    seen = set()
    while waiting:
        path = waiting.pop()
        current = path[-1]
        if current == course_id:
            return [course_id] + path
        if current not in seen:
            seen.add(current)
            waiting.extend(path + [nxt] for nxt in needs.get(current, []))
    return None


def add_prerequisite(course_id, prereq_id):
    """Insert one pair. A duplicate pair raises IntegrityError."""
    with open_cursor(commit=True) as cursor:
        cursor.execute(
            "INSERT INTO course_prerequisites (course_id, prereq_id) VALUES (%s, %s)",
            (course_id, prereq_id),
        )


def delete_prerequisite(course_id, prereq_id):
    """Remove one pair."""
    with open_cursor(commit=True) as cursor:
        cursor.execute(
            "DELETE FROM course_prerequisites WHERE course_id = %s AND prereq_id = %s",
            (course_id, prereq_id),
        )

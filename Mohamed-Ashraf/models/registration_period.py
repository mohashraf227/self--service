"""FR-07: the registration period of each semester."""

from database import open_cursor


def find_period(semester):
    """Return the period of a semester, or None."""
    with open_cursor(dictionary=True) as cursor:
        cursor.execute(
            "SELECT period_id, semester, start_at, end_at FROM registration_periods "
            "WHERE semester = %s",
            (semester,),
        )
        return cursor.fetchone()


def save_period(semester, start_at, end_at):
    """Create or replace the period of a semester. The end must be after the start."""
    if end_at <= start_at:
        raise ValueError("The end must be after the start.")
    with open_cursor(commit=True) as cursor:
        cursor.execute(
            "INSERT INTO registration_periods (semester, start_at, end_at) VALUES (%s, %s, %s) "
            "ON DUPLICATE KEY UPDATE start_at = VALUES(start_at), end_at = VALUES(end_at)",
            (semester, start_at, end_at),
        )


def is_registration_open(semester, now):
    """Return True only when start_at <= now <= end_at. No period means closed."""
    period = find_period(semester)
    if period is None:
        return False
    return period["start_at"] <= now.replace(microsecond=0) <= period["end_at"]

from contextlib import contextmanager
from datetime import datetime, time

import pytest

import controllers.access_guard as guard
import models.section as model
import models.course as course_model


class FakeCursor:
    """Return prepared rows and record every statement."""

    def __init__(self, one=None, many=None):
        self.one, self.many, self.log, self.lastrowid = one, many or [], [], 5

    def execute(self, sql, params=()):
        self.log.append((sql, params))

    def fetchone(self):
        return self.one

    def fetchall(self):
        return self.many


def use_cursor(monkeypatch, cursor):
    @contextmanager
    def fake(dictionary=False, commit=False):
        yield cursor

    monkeypatch.setattr(model, "open_cursor", fake)


def login(client, monkeypatch, role="admin"):
    class User:
        status, must_change_password = "active", False

    User.role = role
    monkeypatch.setattr(guard, "find_user_by_id", lambda uid: User())
    client.application.config["WTF_CSRF_ENABLED"] = False
    with client.session_transaction() as session:
        session["user_id"], session["role"] = 1, role
    return client


FORM = {"course_id": "1", "instructor": "Dr X", "room": "B1", "capacity": "30", "semester": "2026-Fall",
        "day": ["Sunday"], "start": ["10:00"], "end": ["11:00"]}
SECTION = {"section_id": 4, "course_id": 1, "semester": "2026-Fall", "enrolled": 10}


@pytest.fixture
def world(client, monkeypatch):
    state = {"clash": None, "saved": []}
    monkeypatch.setattr(course_model, "find_course", lambda cid: {"course_id": cid})
    monkeypatch.setattr(course_model, "search_courses", lambda *a: [])
    monkeypatch.setattr(model, "find_sections", lambda s: [])
    monkeypatch.setattr(model, "find_slots", lambda s: [])
    monkeypatch.setattr(model, "find_section", lambda s: dict(SECTION, instructor="Dr X", room="B1", capacity=30))
    monkeypatch.setattr(model, "count_course_sections", lambda *a: 0)
    monkeypatch.setattr(model, "find_clash", lambda *a: state["clash"])
    monkeypatch.setattr(model, "add_section", lambda *a: state["saved"].append(a))
    monkeypatch.setattr(model, "update_section", lambda *a: state["saved"].append(a))
    state["client"] = login(client, monkeypatch)
    return state


def send(world, url, **changes):
    return world["client"].post(url, data=dict(FORM, **changes), follow_redirects=True).get_data(as_text=True)


@pytest.mark.parametrize("same, text", [(1, "Instructor Dr X"), (0, "Room B1")])
def test_instructor_and_room_clashes_are_rejected(world, same, text):
    world["clash"] = {"same_instructor": same, "instructor": "Dr X", "room": "B1", "code": "A101", "day": "Sunday"}
    assert text in send(world, "/admin/sections/create") and world["saved"] == []


def test_valid_section_is_saved(world):
    send(world, "/admin/sections/create")
    assert world["saved"][0][5] == [("Sunday", time(10), time(11))]


def test_clash_query_uses_strict_comparison_so_back_to_back_is_allowed(monkeypatch):
    cursor = FakeCursor()
    use_cursor(monkeypatch, cursor)
    assert model.find_clash("2026-Fall", "Dr", "B1", [("Sunday", time(10), time(11))]) is None
    sql, params = cursor.log[0]
    assert "t.start_time < %s AND %s < t.end_time" in sql
    assert params[-2:] == (time(11), time(10))


def test_start_must_be_before_end(world):
    assert "start time must be before" in send(world, "/admin/sections/create", end=["10:00"])


def test_capacity_below_enrolled_is_rejected(world):
    assert "below the 10 enrolled" in send(world, "/admin/sections/4/update", capacity="9")
    assert world["saved"] == []
    send(world, "/admin/sections/4/update", capacity="10")
    assert len(world["saved"]) == 1


def test_delete_is_blocked_with_students_or_references(world, monkeypatch):
    assert "Students are enrolled" in send(world, "/admin/sections/4/delete")
    monkeypatch.setattr(model, "find_section", lambda s: dict(SECTION, enrolled=0))

    def used(section_id):
        from mysql.connector import IntegrityError
        raise IntegrityError("fk")

    monkeypatch.setattr(model, "delete_section", used)
    assert "saved schedule or an override" in send(world, "/admin/sections/4/delete")

from contextlib import contextmanager
from datetime import datetime, time

import pytest

import controllers.access_guard as guard
import models.prerequisite as model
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


COURSES = [{"course_id": i, "code": c, "name": c, "credits": 3} for i, c in ((1, "A101"), (2, "B101"), (3, "C101"))]


@pytest.fixture
def admin(client, monkeypatch):
    added = []
    monkeypatch.setattr(course_model, "search_courses", lambda *a: COURSES)
    monkeypatch.setattr(model, "find_prerequisites", lambda cid: [])
    monkeypatch.setattr(model, "add_prerequisite", lambda a, b: added.append((a, b)))
    return login(client, monkeypatch), added


def post(client, course, prereq):
    return client.post("/admin/prerequisites/create", data={"course_id": course, "prereq_id": prereq},
                       follow_redirects=True).get_data(as_text=True)


def test_self_prerequisite_is_rejected(admin, monkeypatch):
    client, added = admin
    assert "own prerequisite" in post(client, 1, 1) and added == []


@pytest.mark.parametrize("links, course, prereq", [([(2, 1)], 1, 2), ([(2, 3), (3, 1)], 1, 2)])
def test_direct_and_long_circles_are_rejected_by_name(admin, monkeypatch, links, course, prereq):
    client, added = admin
    monkeypatch.setattr(model, "find_all_links", lambda: links)
    page = post(client, course, prereq)
    assert "Circular prerequisite rejected: A101 needs B101" in page and added == []


def test_valid_prerequisite_is_added(admin, monkeypatch):
    client, added = admin
    monkeypatch.setattr(model, "find_all_links", lambda: [])
    assert "Prerequisite added." in post(client, 1, 2) and added == [(1, 2)]


def test_remove_deletes_the_pair(monkeypatch):
    cursor = FakeCursor()
    use_cursor(monkeypatch, cursor)
    model.delete_prerequisite(1, 2)
    assert cursor.log[0][0].startswith("DELETE") and cursor.log[0][1] == (1, 2)


def test_student_gets_403(client, monkeypatch):
    assert login(client, monkeypatch, "student").get("/admin/prerequisites").status_code == 403

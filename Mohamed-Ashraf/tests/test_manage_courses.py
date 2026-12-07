from contextlib import contextmanager
from datetime import datetime, time

import pytest

import controllers.access_guard as guard
import models.course as model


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


@pytest.mark.parametrize("data, text", [
    ({"code": "", "name": "X", "credits": "3"}, "Code and name are required."),
    ({"code": "A1", "name": "X", "credits": "0"}, "Credits must be a number from 1 to 12."),
])
def test_bad_course_form_is_rejected(client, monkeypatch, data, text):
    monkeypatch.setattr(model, "search_courses", lambda *a: [])
    page = login(client, monkeypatch).post("/admin/courses/create", data=data, follow_redirects=True)
    assert text in page.get_data(as_text=True)

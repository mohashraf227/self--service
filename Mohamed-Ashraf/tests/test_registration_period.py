from contextlib import contextmanager
from datetime import datetime, time

import pytest

import controllers.access_guard as guard
import models.registration_period as model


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


PERIOD = {"semester": "2026-Fall", "start_at": datetime(2026, 9, 1, 8), "end_at": datetime(2026, 9, 10, 17)}


@pytest.mark.parametrize("now, expected", [
    (datetime(2026, 9, 5), True),
    (datetime(2026, 9, 1, 7, 59, 59), False),
    (datetime(2026, 9, 10, 17, 0, 0), True),
    (datetime(2026, 9, 10, 17, 0, 1), False),
])
def test_open_only_inside_the_period(monkeypatch, now, expected):
    use_cursor(monkeypatch, FakeCursor(one=PERIOD))
    assert model.is_registration_open("2026-Fall", now) is expected


def test_no_period_means_closed(monkeypatch):
    use_cursor(monkeypatch, FakeCursor())
    assert model.is_registration_open("2026-Fall", datetime(2026, 9, 5)) is False


def test_end_before_start_is_rejected(client, monkeypatch):
    cursor = FakeCursor()
    use_cursor(monkeypatch, cursor)
    page = login(client, monkeypatch).post(
        "/admin/registration/save", data={"start_at": "2026-09-10T08:00", "end_at": "2026-09-01T08:00"},
        follow_redirects=True).get_data(as_text=True)
    assert "end must be after the start" in page
    assert not any(sql.startswith("INSERT") for sql, _ in cursor.log)

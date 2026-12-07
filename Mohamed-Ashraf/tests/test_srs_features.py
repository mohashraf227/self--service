from contextlib import contextmanager
from datetime import date, datetime, timedelta

import pytest
from werkzeug.security import check_password_hash, generate_password_hash

import controllers.access_guard as access_guard
import controllers.admin_controller as admin_controller
import controllers.auth_controller as auth_controller
import controllers.course_controller as course_controller
import controllers.override_controller as override_controller
import controllers.profile_controller as profile_controller
import models.override as override_model
import models.password_reset as reset_model
from app_factory import create_app
from models.user import User

PASSWORD = "Test@12345"
HASH = generate_password_hash(PASSWORD)


def make_user(user_id, email, role, **extra):
    """Build a User like the joined query returns it."""
    row = {"user_id": user_id, "email": email, "password_hash": HASH, "name": email.split("@")[0],
           "must_change_password": 0}
    key = {"student": "student_id", "admin": "admin_id", "advisor": "advisor_id",
           "ta": "ta_user_id", "doctor": "doctor_user_id"}[role]
    row[key] = "X1" if role in ("student", "admin", "advisor") else user_id
    if role == "student":
        row.update(major="CS", level=2, phone="01001234567")
    if role == "ta":
        row["ta_id"] = "T1"
    row.update(extra)
    return User(row)


class World:
    """Fake data plus a record of what the controllers asked the models to do."""

    def __init__(self):
        self.users = {
            "s@example.com": make_user(1, "s@example.com", "student"),
            "a@example.com": make_user(2, "a@example.com", "admin"),
            "v@example.com": make_user(3, "v@example.com", "advisor"),
        }
        self.failed = []       # (user_id, attempts, locked_until)
        self.cleared = []
        self.passwords = []    # (user_id, hash)
        self.reset_ids = []


@pytest.fixture
def world(monkeypatch):
    """App with the user lookups and writes replaced by fakes."""
    data = World()
    by_id = lambda uid: next((u for u in data.users.values() if u.user_id == uid), None)
    monkeypatch.setattr(access_guard, "find_user_by_id", by_id)
    monkeypatch.setattr(auth_controller, "find_user_by_id", by_id)
    monkeypatch.setattr(auth_controller, "find_user_by_email", data.users.get)
    monkeypatch.setattr(auth_controller, "record_failed_login",
                        lambda uid, n, until: data.failed.append((uid, n, until)))
    monkeypatch.setattr(auth_controller, "clear_failed_logins", data.cleared.append)
    monkeypatch.setattr(auth_controller, "set_password",
                        lambda uid, h: data.passwords.append((uid, h)))
    monkeypatch.setattr(auth_controller, "request_reset", data.reset_ids.append)
    monkeypatch.setattr(profile_controller, "find_user_by_id", by_id)
    app = create_app()
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    data.app = app
    return data


def login(app, email, password=PASSWORD, role="student"):
    """Post the login form and return the client and the response."""
    client = app.test_client()
    return client, client.post("/login", data={"email": email, "password": password, "role": role})


# ---- FR-01 lockout ----

def test_four_wrong_passwords_only_count_and_do_not_lock(world):
    """Verify each wrong password saves the new count and no lock before the fifth."""
    for attempts in range(4):
        world.users["s@example.com"].failed_login_attempts = attempts
        _, response = login(world.app, "s@example.com", "wrong-password")
        assert b"Invalid email, password or role." in response.data
    assert world.failed == [(1, 1, None), (1, 2, None), (1, 3, None), (1, 4, None)]


def test_fifth_wrong_password_locks_the_account(world):
    """Verify the fifth failure sets a lock in the future and resets the counter."""
    world.users["s@example.com"].failed_login_attempts = 4
    _, response = login(world.app, "s@example.com", "wrong-password")
    assert b"Too many failed attempts" in response.data
    user_id, attempts, locked_until = world.failed[-1]
    assert (user_id, attempts) == (1, 0)
    assert locked_until > datetime.now() + timedelta(minutes=10)


def test_locked_account_refuses_even_the_right_password(world):
    """Verify a correct password does not open a locked account."""
    world.users["s@example.com"].locked_until = datetime.now() + timedelta(minutes=5)
    client, response = login(world.app, "s@example.com")
    assert response.status_code == 200 and b"Too many failed attempts" in response.data
    assert client.get("/dashboard").status_code == 302 and world.cleared == []


def test_lock_ends_and_a_good_login_clears_the_counter(world):
    """Verify a finished lock lets the user in and clears the counter."""
    world.users["s@example.com"].locked_until = datetime.now() - timedelta(minutes=1)
    _, response = login(world.app, "s@example.com")
    assert response.status_code == 302 and response.headers["Location"].endswith("/dashboard")
    assert world.cleared == [1]


def test_deactivated_account_cannot_log_in(world):
    """Verify an inactive account is refused with a clear message."""
    world.users["s@example.com"].status = "inactive"
    client, response = login(world.app, "s@example.com")
    assert b"deactivated" in response.data
    assert client.get("/dashboard").status_code == 302


# ---- FR-02 temporary password and reset request ----

def test_reset_request_gives_the_same_answer_for_any_id(world):
    """Verify known and unknown IDs get the same message and the request is passed on."""
    client = world.app.test_client()
    texts = []
    for university_id in ("202600001", "no-such-id"):
        response = client.post("/password-reset", data={"university_id": university_id},
                               follow_redirects=True)
        assert response.status_code == 200
        texts.append(b"If this ID exists, an administrator will issue a temporary password." in response.data)
    assert texts == [True, True]
    assert world.reset_ids == ["202600001", "no-such-id"]


def test_temporary_password_forces_a_new_password_before_anything_else(world):
    """Verify a temporary password goes to the change page and every other page redirects there."""
    world.users["s@example.com"].must_change_password = True
    client, response = login(world.app, "s@example.com")
    assert response.headers["Location"].endswith("/change-password")
    assert client.get("/profile").headers["Location"].endswith("/change-password")
    assert client.get("/change-password").status_code == 200


def test_expired_temporary_password_is_refused(world):
    """Verify a temporary password older than 24 hours does not log in."""
    user = world.users["s@example.com"]
    user.must_change_password = True
    user.temp_password_expires_at = datetime.now() - timedelta(minutes=1)
    client, response = login(world.app, "s@example.com")
    assert b"temporary password expired" in response.data
    assert client.get("/dashboard").status_code == 302


def test_new_password_must_differ_match_and_be_long_enough(world):
    """Verify the three password rules and that a good password is saved hashed."""
    world.users["s@example.com"].must_change_password = True
    client, _ = login(world.app, "s@example.com")
    for new, confirm, message in (
        ("short", "short", b"at least 8"),
        ("Another-Pass1", "Different-Pass1", b"do not match"),
        (PASSWORD, PASSWORD, b"different from the current one"),
    ):
        response = client.post("/change-password", data={"new_password": new, "confirm_password": confirm})
        assert message in response.data
    assert world.passwords == []
    response = client.post("/change-password", data={"new_password": "Brand-New-1", "confirm_password": "Brand-New-1"})
    assert response.status_code == 302
    assert world.passwords[0][0] == 1 and check_password_hash(world.passwords[0][1], "Brand-New-1")


class FakeCursor:
    """Answer the queries of the reset and override models and record the writes."""

    def __init__(self, rows=None, rowcount=1):
        self.rows = list(rows or [])
        self.rowcount = rowcount
        self.writes = []
        self.lastrowid = 77

    def execute(self, sql, params=()):
        """Record writes and keep the SQL of every statement."""
        self.writes.append((sql, params))

    def fetchone(self):
        """Return the next prepared row, or None."""
        return self.rows.pop(0) if self.rows else None


@pytest.fixture
def use_cursor(monkeypatch):
    """Point a model module at a FakeCursor."""

    def install(module, cursor):
        @contextmanager
        def fake(dictionary=False, commit=False):
            yield cursor

        monkeypatch.setattr(module, "open_cursor", fake)

    return install


def test_reset_request_model_skips_unknown_ids_and_duplicates(use_cursor):
    """Verify nothing is inserted for an unknown ID or when a request is already pending."""
    cursor = FakeCursor(rows=[None])
    use_cursor(reset_model, cursor)
    reset_model.request_reset("nope")
    assert not any(sql.startswith("INSERT") for sql, _ in cursor.writes)
    cursor = FakeCursor(rows=[{"user_id": 1}, {"request_id": 9}])
    use_cursor(reset_model, cursor)
    reset_model.request_reset("202600001")
    assert not any(sql.startswith("INSERT") for sql, _ in cursor.writes)
    cursor = FakeCursor(rows=[{"user_id": 1}, None])
    use_cursor(reset_model, cursor)
    reset_model.request_reset("202600001")
    insert = [w for w in cursor.writes if w[0].startswith("INSERT")]
    assert len(insert) == 1 and insert[0][1][0] == 1 and "'Pending'" in insert[0][0]


def test_issue_temp_password_stores_only_a_hash_that_expires_in_24_hours(use_cursor):
    """Verify the hash, the 24 hour expiry, and that a handled request returns None."""
    cursor = FakeCursor()
    use_cursor(reset_model, cursor)
    now = datetime(2026, 11, 28, 12, 0)
    temp = reset_model.issue_temp_password(5, 2, now=now)
    assert temp and any(c.isdigit() for c in temp) and any(c.isalpha() for c in temp)
    sql, params = cursor.writes[1]
    assert "must_change_password = TRUE" in sql
    assert check_password_hash(params[0], temp) and params[0] != temp
    assert params[1] == now + timedelta(hours=24)
    handled = FakeCursor(rowcount=0)
    use_cursor(reset_model, handled)
    assert reset_model.issue_temp_password(5, 2) is None
    assert len(handled.writes) == 1


# ---- FR-03 profile ----

def test_profile_rejects_bad_phone_and_never_changes_the_student_id(world, monkeypatch):
    """Verify an invalid phone is refused, and a valid save passes phone, major and year only."""
    saved = []
    monkeypatch.setattr(profile_controller, "update_user_name", lambda uid, n: saved.append(("name", n)))
    monkeypatch.setattr(profile_controller, "update_student_profile",
                        lambda uid, phone, major, level: saved.append(("profile", uid, phone, major, level)))
    client, _ = login(world.app, "s@example.com")
    for bad in ("abc", "123", "+20 100 12x4567", "1" * 16):
        response = client.post("/profile/update", data={"name": "N", "phone": bad, "major": "CS", "level": "2"},
                               follow_redirects=True)
        assert b"Phone must be 8 to 15 digits" in response.data
    assert saved == []
    client.post("/profile/update", data={"name": "New Name", "phone": "+20 100-123-4567", "major": "AI",
                                         "level": "3", "student_id": "HACKED"})
    assert saved == [("name", "New Name"), ("profile", 1, "+201001234567", "AI", 3)]
    page = client.get("/profile").get_data(as_text=True)
    assert 'name="student_id"' not in page and "disabled" in page


def test_profile_rejects_bad_year(world):
    """Verify a year outside 1 to 8 is refused."""
    client, _ = login(world.app, "s@example.com")
    response = client.post("/profile/update", data={"name": "N", "phone": "", "major": "CS", "level": "9"},
                           follow_redirects=True)
    assert b"Year must be a number from 1 to 8" in response.data


# ---- FR-04 / FR-08 courses and department ----

def test_search_passes_the_department_filter_and_suggests_clearing(world, monkeypatch):
    """Verify the department reaches the model and an empty result suggests clearing the filters."""
    calls = []
    monkeypatch.setattr(course_controller.course_model, "search_courses",
                        lambda *args: calls.append(args) or [])
    monkeypatch.setattr(course_controller.course_model, "find_departments", lambda: ["Physics"])
    monkeypatch.setattr(course_controller.course_model, "find_prerequisite_codes", lambda: {})
    client, _ = login(world.app, "s@example.com")
    page = client.get("/course-catalog?keyword=x&department=Physics&credits=3&day=Sunday").get_data(as_text=True)
    assert calls == [("x", "Physics", 3, "Sunday")]
    assert "No courses found." in page and "Clear the filters" in page


def test_course_model_builds_the_department_filter(use_cursor):
    """Verify the department, credits and day filters are in the SQL as parameters."""
    import models.course as course_model

    cursor = FakeCursor()
    cursor.fetchall = lambda: []
    use_cursor(course_model, cursor)
    course_model.search_courses("os", "Physics", 4, "Monday")
    sql, params = cursor.writes[0]
    assert "c.department = %s" in sql and "t.day = %s" in sql and "c.credits = %s" in sql
    assert params == ["%os%", "%os%", "Physics", 4, "Monday"]


@pytest.fixture
def admin_client(world):
    """A logged-in admin client."""
    client, _ = login(world.app, "a@example.com", role="admin")
    return client


def test_admin_adds_a_course_with_department_and_rejects_a_duplicate_code(admin_client, monkeypatch):
    """Verify the department is saved and a duplicate code shows an error."""
    added = []
    model = admin_controller.course_model
    monkeypatch.setattr(model, "search_courses", lambda *a: [])
    monkeypatch.setattr(model, "add_course", lambda *values: added.append(values))
    admin_client.post("/admin/courses/create", data={"code": "cs101", "name": "Intro", "credits": "3",
                                                     "department": "Computer Science", "description": ""})
    assert added == [("CS101", "Intro", 3, "Computer Science", "")]

    def duplicate(*values):
        raise admin_controller.IntegrityError("dup")

    monkeypatch.setattr(model, "add_course", duplicate)
    response = admin_client.post("/admin/courses/create", data={"code": "CS101", "name": "Intro", "credits": "3"},
                                 follow_redirects=True)
    assert b"already exists" in response.data


def test_admin_cannot_delete_a_course_with_enrollments(admin_client, monkeypatch):
    """Verify a course with enrolled students is not deleted and the reason is shown."""
    model = admin_controller.course_model
    deleted = []
    monkeypatch.setattr(model, "search_courses", lambda *a: [])
    monkeypatch.setattr(model, "count_course_enrollments", lambda cid: 4)
    monkeypatch.setattr(model, "delete_course", deleted.append)
    response = admin_client.post("/admin/courses/1/delete", follow_redirects=True)
    assert b"enrollment records" in response.data and deleted == []


def test_course_pages_are_admin_only(world):
    """Verify a student gets 403 on the admin pages."""
    client, _ = login(world.app, "s@example.com")
    for path in ("/admin/users", "/admin/courses", "/admin/password-resets"):
        assert client.get(path).status_code == 403
    assert client.get("/advisor/requests").status_code == 403


# ---- FR-20 accounts ----

def test_admin_cannot_deactivate_self_and_student_with_enrollments_needs_confirmation(admin_client, world, monkeypatch):
    """Verify the self check, the confirmation for an enrolled student, and reactivation."""
    changes = []
    monkeypatch.setattr(admin_controller, "find_all_users", lambda: list(world.users.values()))
    monkeypatch.setattr(admin_controller, "find_user_by_id",
                        lambda uid: next((u for u in world.users.values() if u.user_id == uid), None))
    monkeypatch.setattr(admin_controller, "set_user_status", lambda uid, status: changes.append((uid, status)))
    monkeypatch.setattr(admin_controller, "count_active_enrollments", lambda uid: 2)
    response = admin_client.post("/admin/users/2/status", data={"action": "deactivate"}, follow_redirects=True)
    assert b"cannot deactivate your own account" in response.data and changes == []
    response = admin_client.post("/admin/users/1/status", data={"action": "deactivate"}, follow_redirects=True)
    assert b"active enrollments" in response.data and changes == []
    admin_client.post("/admin/users/1/status", data={"action": "deactivate", "confirm": "yes"})
    admin_client.post("/admin/users/1/status", data={"action": "reactivate"})
    assert changes == [(1, "inactive"), (1, "active")]


def test_admin_creates_an_account_with_a_role_and_a_temporary_password(admin_client, monkeypatch):
    """Verify the role fields and a 24 hour temporary password reach add_user, and it is shown once."""
    created = []

    def add_user(email, password_hash, name, role, **fields):
        created.append((email, name, role, fields, password_hash))
        return 50

    monkeypatch.setattr(admin_controller, "add_user", add_user)
    response = admin_client.post("/admin/users/create", data={
        "role": "advisor", "name": "Dr V", "email": "NEW@example.com", "advisor_id": "V9",
        "department": "CS", "student_id": "ignored"})
    email, name, role, fields, password_hash = created[0]
    assert (email, role) == ("new@example.com", "advisor")
    assert fields["advisor_id"] == "V9" and fields["department"] == "CS" and "student_id" not in fields
    assert fields["temp_expires_at"] > datetime.now() + timedelta(hours=23)
    shown = response.get_data(as_text=True)
    assert b"Temporary password" in response.data and "<strong>" in shown
    assert not any(c in shown for c in [password_hash])


def test_admin_issues_a_reset_once(admin_client, monkeypatch):
    """Verify the temporary password is shown, and a handled request shows a message instead."""
    answers = iter(["Temp12345x", None])
    monkeypatch.setattr(admin_controller, "issue_temp_password", lambda rid, aid: next(answers))
    monkeypatch.setattr(admin_controller, "find_pending_requests", lambda: [])
    first = admin_client.post("/admin/password-resets/3/issue")
    assert b"Temp12345x" in first.data
    second = admin_client.post("/admin/password-resets/3/issue", follow_redirects=True)
    assert b"already handled" in second.data and b"Temp12345x" not in second.data


# ---- FR-18 override ----

SECTION = {"section_id": 7, "course_id": 3, "semester": "2026-Fall", "credits": 3, "code": "CSAI301",
           "name": "Graphics", "seats_remaining": 5, "capacity": 40, "instructor": "Dr", "room": "B1"}


@pytest.fixture
def enrollment(world, monkeypatch):
    """A student client with the override model replaced by fakes."""
    state = {"rule": "prerequisite", "created": [], "enrolled": [], "section": dict(SECTION), "duplicate": False}
    model = override_controller.override_model
    monkeypatch.setattr(model, "find_section", lambda sid: state["section"])
    monkeypatch.setattr(model, "find_blocking_rule", lambda uid, section: state["rule"])
    monkeypatch.setattr(model, "enroll", lambda uid, section: state["enrolled"].append(section["code"]))
    monkeypatch.setattr(model, "create_request",
                        lambda sid, secid, rule, reason: None if state["duplicate"] else state["created"].append((sid, secid, rule, reason)) or 1)
    monkeypatch.setattr(model, "find_sections", lambda semester: [SECTION])
    monkeypatch.setattr(model, "find_requests_of_student", lambda sid: [
        {"code": "CSAI301", "rule_type": "prerequisite", "reason": "r", "status": "Approved", "decision_date": date(2026, 11, 2)}])
    client, _ = login(world.app, "s@example.com")
    state["client"] = client
    return state


def test_blocked_enrollment_offers_an_override_and_needs_a_reason(enrollment):
    """Verify a prerequisite block shows the override form, an empty reason is refused, a reason is stored."""
    client = enrollment["client"]
    page = client.post("/enroll/7").get_data(as_text=True)
    assert "prerequisite is missing" in page and "Send to advisor" in page
    assert enrollment["enrolled"] == []
    response = client.post("/overrides/7", data={"reason": "  "})
    assert b"Write a reason" in response.data and enrollment["created"] == []
    client.post("/overrides/7", data={"reason": "I took it elsewhere"})
    assert enrollment["created"] == [(1, 7, "prerequisite", "I took it elsewhere")]


def test_full_section_cannot_be_overridden(enrollment):
    """Verify a full section gives no override form and no request is stored."""
    enrollment["rule"] = "full"
    client = enrollment["client"]
    response = client.post("/enroll/7", follow_redirects=True)
    assert b"cannot be overridden" in response.data and b"Send to advisor" not in response.data
    client.post("/overrides/7", data={"reason": "please"})
    assert enrollment["created"] == []


def test_unblocked_enrollment_enrolls_and_duplicate_request_is_refused(enrollment):
    """Verify a free section enrolls, and a second pending request is refused."""
    enrollment["rule"] = None
    enrollment["client"].post("/enroll/7")
    assert enrollment["enrolled"] == ["CSAI301"]
    enrollment["rule"] = "credit_limit"
    enrollment["duplicate"] = True
    response = enrollment["client"].post("/overrides/7", data={"reason": "x"}, follow_redirects=True)
    assert b"already have a pending request" in response.data


def test_student_sees_the_outcome_of_the_request(enrollment):
    """Verify the enroll page lists the request with its status."""
    page = enrollment["client"].get("/enroll").get_data(as_text=True)
    assert "Approved" in page and "CSAI301" in page


def test_advisor_decides_and_sees_the_messages(world, monkeypatch):
    """Verify the advisor can approve, reject and gets a clear message for decided or full requests."""
    results = iter(["approved", "rejected", "decided", "full"])
    seen = []
    model = override_controller.override_model
    monkeypatch.setattr(model, "find_pending_for_advisor", lambda aid: [])
    monkeypatch.setattr(model, "decide_request",
                        lambda rid, aid, decision: seen.append((rid, aid, decision)) or next(results))
    client, _ = login(world.app, "v@example.com", role="advisor")
    assert b"No pending requests" in client.get("/advisor/requests").data
    texts = []
    for decision in ("approved", "rejected", "approved", "approved"):
        texts.append(client.post("/advisor/requests/4/decision", data={"decision": decision}, follow_redirects=True).get_data(as_text=True))
    assert "student is enrolled" in texts[0] and "Override rejected" in texts[1]
    assert "already answered or has expired" in texts[2] and "cannot be overridden" in texts[3]
    assert seen[0] == (4, 3, "approved")
    client.post("/advisor/requests/4/decision", data={"decision": "hack"})
    assert len(seen) == 4


def test_decide_request_model_enrolls_only_on_approval(use_cursor):
    """Verify approval updates the request and inserts the enrollment together, rejection does not enroll."""
    pending = {"student_id": 1, "section_id": 7, "status": "Pending"}
    cursor = FakeCursor(rows=[pending, dict(SECTION)])
    use_cursor(override_model, cursor)
    assert override_model.decide_request(4, 3, "approved", today=date(2026, 11, 28)) == "approved"
    sqls = [sql for sql, _ in cursor.writes]
    assert any(s.startswith("UPDATE override_requests") for s in sqls)
    enrol = [w for w in cursor.writes if w[0].startswith("INSERT INTO enrollments")]
    assert enrol and enrol[0][1] == (1, 3, "2026-Fall", date(2026, 9, 1))
    cursor = FakeCursor(rows=[pending])
    use_cursor(override_model, cursor)
    assert override_model.decide_request(4, 3, "rejected") == "rejected"
    assert not any(s.startswith("INSERT") for s, _ in cursor.writes)
    cursor = FakeCursor(rows=[{**pending, "status": "Approved"}])
    use_cursor(override_model, cursor)
    assert override_model.decide_request(4, 3, "rejected") == "decided"
    cursor = FakeCursor(rows=[pending, {**SECTION, "seats_remaining": 0}])
    use_cursor(override_model, cursor)
    assert override_model.decide_request(4, 3, "approved") == "full"
    assert not any(s.startswith("UPDATE") for s, _ in cursor.writes)
    cursor = FakeCursor(rows=[None])
    use_cursor(override_model, cursor)
    assert override_model.decide_request(4, 3, "approved") == "missing"


def test_blocking_rule_order_and_credit_limit(use_cursor):
    """Verify taken, full, prerequisite and credit limit are found in that order."""
    section = dict(SECTION)
    use_cursor(override_model, FakeCursor(rows=[{"total": 1}]))
    assert override_model.find_blocking_rule(1, section) == "taken"
    use_cursor(override_model, FakeCursor(rows=[{"total": 0}]))
    assert override_model.find_blocking_rule(1, {**section, "seats_remaining": 0}) == "full"
    use_cursor(override_model, FakeCursor(rows=[{"total": 0}, {"total": 1}]))
    assert override_model.find_blocking_rule(1, section) == "prerequisite"
    use_cursor(override_model, FakeCursor(rows=[{"total": 0}, {"total": 0}, {"min_completed_credits": None}, {"total": 16}]))
    assert override_model.find_blocking_rule(1, section) == "credit_limit"
    use_cursor(override_model, FakeCursor(rows=[{"total": 0}, {"total": 0}, {"min_completed_credits": None}, {"total": 15}]))
    assert override_model.find_blocking_rule(1, section) is None


def test_min_completed_credits_blocks_the_internship_until_80(use_cursor):
    """Verify a course with a completed-credit rule is blocked below the minimum and open at it."""
    section = dict(SECTION)
    below = [{"total": 0}, {"total": 0}, {"min_completed_credits": 80}, {"total": 77}]
    use_cursor(override_model, FakeCursor(rows=below))
    assert override_model.find_blocking_rule(1, section) == "min_credits"
    assert "min_credits" not in override_model.RULES           # it cannot be overridden
    enough = [{"total": 0}, {"total": 0}, {"min_completed_credits": 80}, {"total": 80}, {"total": 0}]
    use_cursor(override_model, FakeCursor(rows=enough))
    assert override_model.find_blocking_rule(1, section) is None


def test_completed_credit_sum_counts_only_passed_or_transferred_courses(use_cursor):
    """Verify the SQL that sums credits uses completed or transferred, non-F enrollments of the student."""
    cursor = FakeCursor(rows=[{"total": 0}, {"total": 0}, {"min_completed_credits": 92}, {"total": 100}, {"total": 0}])
    use_cursor(override_model, cursor)
    override_model.find_blocking_rule(7, dict(SECTION))
    sql, params = [w for w in cursor.writes if "SUM(c.credits)" in w[0] and "IN (" in w[0]][0]
    assert "'completed', 'transferred'" in sql and "'D'" in sql and "'D-'" not in sql and "'F'" not in sql and params == (7,)


def test_unanswered_requests_expire(use_cursor):
    """Verify pending requests older than the expiry are marked Expired."""
    cursor = FakeCursor(rowcount=2)
    use_cursor(override_model, cursor)
    assert override_model.expire_old_requests(now=datetime(2026, 11, 28)) == 2
    sql, params = cursor.writes[0]
    assert "'Expired'" in sql and "status = 'Pending'" in sql
    assert params == (date(2026, 11, 21),)


def test_add_user_supports_advisor_and_temp_password(use_cursor):
    """Verify advisor fields are validated and a temporary password sets the flag."""
    import models.user as user_model

    with pytest.raises(ValueError):
        user_model.add_user("a@b.c", "h", "N", "advisor")
    cursor = FakeCursor()
    use_cursor(user_model, cursor)
    expires = datetime(2026, 11, 29)
    user_model.add_user("a@b.c", "h", "N", "advisor", advisor_id="V1", department="CS", temp_expires_at=expires)
    assert "must_change_password" in cursor.writes[0][0] and cursor.writes[0][1][-1] == expires
    assert "INSERT INTO advisors (user_id, advisor_id, department)" in cursor.writes[1][0]


def test_add_user_needs_a_ta_id_for_a_ta(use_cursor):
    """Verify a TA without ta_id is refused and a TA row is written with its ta_id."""
    import models.user as user_model

    with pytest.raises(ValueError, match="ta_id"):
        user_model.add_user("t@b.c", "h", "N", "ta")
    cursor = FakeCursor()
    use_cursor(user_model, cursor)
    user_model.add_user("t@b.c", "h", "N", "ta", ta_id="T5")
    assert "INSERT INTO tas (user_id, ta_id)" in cursor.writes[1][0] and cursor.writes[1][1][1] == "T5"


# ---- empty catalog: no courses, sections or enrollments ----

def test_every_page_works_with_no_courses_sections_or_enrollments(world, monkeypatch):
    """Verify the student, advisor, TA and admin pages all render with an empty catalog."""
    import controllers.gpa_controller as gpa_controller
    import controllers.degree_progress_controller as progress_controller
    import controllers.ta_controller as ta_controller
    import models.course as course_model

    monkeypatch.setattr(gpa_controller, "find_student_semesters", lambda uid: [])
    monkeypatch.setattr(gpa_controller, "find_student_records", lambda uid, semester=None: [])
    monkeypatch.setattr(progress_controller, "find_student_records", lambda uid, semester=None: [])
    monkeypatch.setattr(progress_controller, "find_degree_plan", lambda: [])
    monkeypatch.setattr(course_model, "search_courses", lambda *a: [])
    monkeypatch.setattr(course_model, "find_departments", lambda: [])
    monkeypatch.setattr(course_model, "find_prerequisite_codes", lambda: {})
    model = override_controller.override_model
    monkeypatch.setattr(model, "find_sections", lambda semester: [])
    monkeypatch.setattr(model, "find_requests_of_student", lambda sid: [])
    monkeypatch.setattr(model, "find_pending_for_advisor", lambda aid: [])
    monkeypatch.setattr(admin_controller, "find_all_users", lambda: [])
    monkeypatch.setattr(admin_controller, "find_pending_requests", lambda: [])
    monkeypatch.setattr(ta_controller, "find_requestable_courses", lambda ta_id: [])
    monkeypatch.setattr(ta_controller, "find_requests_by_ta", lambda ta_id: [])
    monkeypatch.setattr(ta_controller, "count_active_requests", lambda ta_id: 0)
    world.users["t@example.com"] = make_user(5, "t@example.com", "ta")

    student, _ = login(world.app, "s@example.com")
    for path, text in (
        ("/course-catalog", b"No courses found"),
        ("/semester-gpa", b"No semester records yet"),
        ("/gpa/cumulative", b"Cumulative GPA"),
        ("/degree-progress", b"No completed courses"),
        ("/enroll", b"No sections for this semester"),
    ):
        response = student.get(path)
        assert response.status_code == 200 and text in response.data, path
    admin, _ = login(world.app, "a@example.com", role="admin")
    for path in ("/course-catalog", "/admin/courses", "/admin/users", "/admin/password-resets", "/dashboard"):
        assert admin.get(path).status_code == 200, path
    assert b"No courses yet" in admin.get("/admin/courses").data
    advisor, _ = login(world.app, "v@example.com", role="advisor")
    assert advisor.get("/advisor/requests").status_code == 200
    ta, _ = login(world.app, "t@example.com", role="ta")
    assert ta.get("/ta/course-requests").status_code == 200


# ---- the advisor can only review override requests ----

ADVISOR_ENDPOINTS = {"dashboard", "profile", "profile_update", "advisor_requests", "advisor_decide",
                     "change_password", "logout"}
PUBLIC_ENDPOINTS = {"home", "login", "register", "password_reset_request", "static"}


def test_advisor_is_refused_on_every_page_except_the_review_pages(world, monkeypatch):
    """Verify, for every route in the app, that an advisor gets 403 unless it is one of the advisor pages."""
    advisor, _ = login(world.app, "v@example.com", role="advisor")
    refused = []
    for rule in world.app.url_map.iter_rules():
        if rule.endpoint in ADVISOR_ENDPOINTS | PUBLIC_ENDPOINTS:
            continue
        path = rule.rule
        path = __import__("re").sub(r"<int:\w+>", "1", path)
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            response = advisor.open(path, method=method)
            assert response.status_code == 403, f"{method} {path} ({rule.endpoint}) gave {response.status_code}"
            refused.append(rule.endpoint)
    # Spot check that the sweep really covered the other roles' pages.
    for endpoint in ("course_catalog", "admin_users", "admin_create_user", "admin_courses", "admin_resets",
                     "semester_gpa", "cumulative_gpa", "degree_progress", "enroll_page", "ta_course_requests",
                     "ta_my_courses", "doctor_requests", "doctor_decide_request", "admin_user_status",
                     "ta_grades", "ta_grades_course", "doctor_grades", "doctor_grades_submit", "my_grades"):
        assert endpoint in refused, endpoint


def test_advisor_pages_and_menu_show_only_the_review_pages(world, monkeypatch):
    """Verify the advisor sees the review page and own profile, and no link to other role pages."""
    monkeypatch.setattr(override_controller.override_model, "find_pending_for_advisor", lambda aid: [])
    advisor, _ = login(world.app, "v@example.com", role="advisor")
    assert advisor.get("/advisor/requests").status_code == 200
    assert advisor.get("/profile").status_code == 200
    page = advisor.get("/dashboard").get_data(as_text=True)
    for hidden in ("/course-catalog", "/admin/", "/enroll", "/ta/", "/doctor/", "/semester-gpa"):
        assert hidden not in page, hidden
    assert "/advisor/requests" in page


def test_other_roles_still_reach_the_course_catalog(world, monkeypatch):
    """Verify taking the catalog away from the advisor did not close it for the other roles."""
    import models.course as course_model

    monkeypatch.setattr(course_model, "search_courses", lambda *a: [])
    monkeypatch.setattr(course_model, "find_departments", lambda: [])
    monkeypatch.setattr(course_model, "find_prerequisite_codes", lambda: {})
    for email, role in (("s@example.com", "student"), ("a@example.com", "admin")):
        client, _ = login(world.app, email, role=role)
        assert client.get("/course-catalog").status_code == 200


def test_catalog_shows_prerequisites_credit_rule_and_note(world, monkeypatch):
    """Verify the catalog lists prerequisite codes, the completed-credit rule and the note."""
    import models.course as course_model

    rows = [
        {"course_id": 1, "code": "CSAI 253", "name": "Machine Learning", "credits": 3, "department": None,
         "description": None, "min_completed_credits": None, "prerequisite_note": None},
        {"course_id": 2, "code": "CSAI 399", "name": "Internship", "credits": 4, "department": None,
         "description": None, "min_completed_credits": 80, "prerequisite_note": None},
        {"course_id": 3, "code": "ENGL 156", "name": "Technical English 1", "credits": 2, "department": None,
         "description": None, "min_completed_credits": None, "prerequisite_note": "ENGL 004, if placed"},
    ]
    monkeypatch.setattr(course_model, "search_courses", lambda *a: rows)
    monkeypatch.setattr(course_model, "find_departments", lambda: [])
    monkeypatch.setattr(course_model, "find_prerequisite_codes", lambda: {1: ["CSAI 201", "MATH 105"]})
    client, _ = login(world.app, "s@example.com")
    page = client.get("/course-catalog").get_data(as_text=True)
    assert "CSAI 201, MATH 105" in page and "After 80 completed credits" in page and "ENGL 004, if placed" in page
    assert page.count("None") >= 2    # the courses with no prerequisite rows


def test_curriculum_import_file_matches_the_official_tables():
    """Verify key rows of the import SQL: counts, the two credit rules, the ENGL 156 note, SW 251 with none."""
    import re
    from pathlib import Path

    sql = (Path(__file__).resolve().parent.parent / "sql" / "import_curriculum_zewail.sql").read_text()
    pairs = set(re.findall(r"JOIN courses p ON p\.code = '([^']+)' WHERE c\.code = '([^']+)'", sql))
    assert len(pairs) == 42 and sql.count("INSERT IGNORE INTO course_prerequisites") == 42
    assert {("CSAI 201", "CSAI 253"), ("MATH 105", "CSAI 253"), ("MATH 103", "MATH 303"),
            ("MATH 104", "MATH 303"), ("DSAI 308", "DSAI 406")} <= pairs
    assert not any(course == "SW 251" for _, course in pairs)       # the chart drew one; the official table has none
    assert not any(course == "DSAI 456" for _, course in pairs)
    assert not any(course == "ENGL 156" for _, course in pairs)
    assert "'CSAI 399', 'Internship', 4, 0, 12, 80, NULL" in sql
    assert "'CSAI 498', 'Senior Project - Part 1', 1, 0, 3, 92, NULL" in sql
    assert "ENGL 004, if the student was placed in ENGL 003" in sql
    assert len(re.findall(r"^\s+\('", sql, re.M)) == 63
    assert "DELETE" not in sql.upper().replace("DELETES NOTHING", "")


def test_minimum_passing_grade_for_the_guard_is_d():
    """Verify D and above pass (and P, and no grade); D-, F, NP, W, I and AU do not."""
    passing = override_model.PASSING_FOR_GUARD
    assert {"A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "P"} == set(passing)
    for failing in ("D-", "F", "NP", "W", "I", "AU"):
        assert failing not in passing


def test_all_three_guard_queries_use_the_d_minimum(use_cursor):
    """Verify taken, prerequisite and completed-credit queries all test the same passing list."""
    cursor = FakeCursor(rows=[{"total": 0}, {"total": 0}, {"min_completed_credits": 80}, {"total": 80}, {"total": 0}])
    use_cursor(override_model, cursor)
    override_model.find_blocking_rule(7, dict(SECTION))
    graded = [w[0] for w in cursor.writes if "enrollments" in w[0] and "grade" in w[0]]
    assert len(graded) == 3
    for sql in graded:
        assert "'D'" in sql and "'D-'" not in sql and "<> 'F'" not in sql

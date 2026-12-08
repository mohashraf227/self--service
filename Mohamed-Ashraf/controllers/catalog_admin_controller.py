"""Admin pages for prerequisites (FR-05), sections (FR-06) and the registration period (FR-07)."""

from datetime import datetime

from flask import current_app, flash, redirect, render_template, request, url_for
from mysql.connector import IntegrityError

from models.course import DAYS
from repositories.repository_factory import RepositoryFactory

MAX_SLOTS = 3


def _repo(name):
    return RepositoryFactory.get_repository(name)


def _semester():
    return current_app.config.get("CURRENT_SEMESTER", "2026-Fall")


def _time_text(value):
    """Turn a MySQL TIME (timedelta or time) into HH:MM."""
    if hasattr(value, "total_seconds"):
        minutes = int(value.total_seconds()) // 60
        return f"{minutes // 60:02d}:{minutes % 60:02d}"
    return value.strftime("%H:%M")


class CatalogAdminController:
    """Manage prerequisites, sections and the registration period."""

    # ---- FR-05 ----

    def show_prerequisites(self):
        """Show the course picker and the prerequisites of the picked course."""
        courses = _repo("course").search_courses()
        course_id = request.args.get("course_id", type=int)
        course = next((c for c in courses if c["course_id"] == course_id), None)
        prerequisites = _repo("prerequisite").find_prerequisites(course_id) if course else []
        return render_template(
            "admin/admin_prerequisites.html",
            courses=courses, course=course, prerequisites=prerequisites,
        )

    def create_prerequisite(self):
        """Add a prerequisite unless it is the course itself, a duplicate or a circle."""
        course_id = request.form.get("course_id", type=int)
        prereq_id = request.form.get("prereq_id", type=int)
        codes = {c["course_id"]: c["code"] for c in _repo("course").search_courses()}
        if course_id not in codes or prereq_id not in codes:
            flash("Choose a course and a prerequisite.", "error")
            return redirect(url_for("admin_prerequisites"))
        back = redirect(url_for("admin_prerequisites", course_id=course_id))
        if course_id == prereq_id:
            flash("A course cannot be its own prerequisite.", "error")
            return back
        repository = _repo("prerequisite")
        if any(p["course_id"] == prereq_id for p in repository.find_prerequisites(course_id)):
            flash("This prerequisite is already set.", "error")
            return back
        path = repository.find_cycle_path(course_id, prereq_id)
        if path:
            chain = " needs ".join(codes.get(i, str(i)) for i in path)
            flash(f"Circular prerequisite rejected: {chain}.", "error")
            return back
        try:
            repository.add_prerequisite(course_id, prereq_id)
        except IntegrityError:
            flash("This prerequisite could not be saved.", "error")
            return back
        flash("Prerequisite added.", "success")
        return back

    def delete_prerequisite(self, course_id, prereq_id):
        """Remove one prerequisite."""
        _repo("prerequisite").delete_prerequisite(course_id, prereq_id)
        flash("Prerequisite removed.", "success")
        return redirect(url_for("admin_prerequisites", course_id=course_id))

    # ---- FR-06 ----

    def _render_sections(self, section=None, slots=()):
        repository = _repo("section")
        sections = repository.find_sections(_semester())
        for item in sections:
            item["times"] = [
                f"{t['day']} {_time_text(t['start_time'])}-{_time_text(t['end_time'])}"
                for t in item["slots"]
            ]
        rows = [
            {"day": t["day"], "start": _time_text(t["start_time"]), "end": _time_text(t["end_time"])}
            for t in slots
        ]
        rows += [{"day": "", "start": "", "end": ""}] * max(0, MAX_SLOTS - len(rows))
        return render_template(
            "admin/admin_sections.html",
            sections=sections, section=section, rows=rows, days=DAYS,
            semester=_semester(), courses=_repo("course").search_courses(),
        )

    def show_sections(self):
        """List the sections of the current semester with the add form."""
        return self._render_sections()

    def show_edit_section(self, section_id):
        """Show the edit form of one section."""
        section = _repo("section").find_section(section_id)
        if section is None:
            flash("Section not found.", "error")
            return redirect(url_for("admin_sections"))
        return self._render_sections(section, _repo("section").find_slots(section_id))

    def _read_section_form(self):
        """Return the cleaned fields, or an error message."""
        course_id = request.form.get("course_id", type=int)
        instructor = request.form.get("instructor", "").strip()
        room = request.form.get("room", "").strip()
        capacity = request.form.get("capacity", "").strip()
        semester = request.form.get("semester", "").strip()
        if not course_id or _repo("course").find_course(course_id) is None:
            return None, "Choose a course."
        if not instructor or not room or not semester:
            return None, "Instructor, room and semester are required."
        if len(instructor) > 100 or len(room) > 30 or len(semester) > 20:
            return None, "Instructor, room or semester is too long."
        if not capacity.isdecimal() or not 1 <= int(capacity) <= 1000:
            return None, "Capacity must be a number from 1 to 1000."
        slots = []
        rows = zip(request.form.getlist("day"), request.form.getlist("start"),
                   request.form.getlist("end"))
        for day, start, end in rows:
            if not (day or start or end):
                continue
            if day not in DAYS:
                return None, "Choose a day for every time slot."
            try:
                start_time = datetime.strptime(start, "%H:%M").time()
                end_time = datetime.strptime(end, "%H:%M").time()
            except ValueError:
                return None, "Enter a start and an end time for every time slot."
            if start_time >= end_time:
                return None, "The start time must be before the end time."
            if any(d == day and start_time < e and s < end_time for d, s, e in slots):
                return None, "Two time slots of this section overlap."
            slots.append((day, start_time, end_time))
        if not slots:
            return None, "Add at least one time slot."
        return (course_id, instructor, room, int(capacity), semester, slots), None

    def _check_rules(self, values, exclude_id=0):
        """Return the message of a broken section rule, or None."""
        course_id, instructor, room, _, semester, slots = values
        repository = _repo("section")
        if repository.count_course_sections(course_id, semester, exclude_id):
            return "This course already has a section in this semester."
        clash = repository.find_clash(semester, instructor, room, slots, exclude_id)
        if clash:
            what = (f"Instructor {clash['instructor']}" if clash["same_instructor"]
                    else f"Room {clash['room']}")
            return f"{what} is already used by {clash['code']} at an overlapping time on {clash['day']}."
        return None

    def create_section(self):
        """Add a section when no rule is broken."""
        values, error = self._read_section_form()
        error = error or self._check_rules(values)
        if error:
            flash(error, "error")
            return redirect(url_for("admin_sections"))
        try:
            _repo("section").add_section(*values)
        except IntegrityError:
            flash("The section could not be saved.", "error")
            return redirect(url_for("admin_sections"))
        flash("Section added.", "success")
        return redirect(url_for("admin_sections"))

    def update_section(self, section_id):
        """Save a section. Capacity cannot drop below the enrolled students."""
        section = _repo("section").find_section(section_id)
        if section is None:
            flash("Section not found.", "error")
            return redirect(url_for("admin_sections"))
        values, error = self._read_section_form()
        if not error and section["enrolled"]:
            if (values[0], values[4]) != (section["course_id"], section["semester"]):
                error = "Students are enrolled, so the course and semester cannot change."
            elif values[3] < section["enrolled"]:
                error = f"Capacity cannot be below the {section['enrolled']} enrolled students."
        error = error or self._check_rules(values, section_id)
        if error:
            flash(error, "error")
            return redirect(url_for("admin_edit_section", section_id=section_id))
        try:
            _repo("section").update_section(section_id, *values)
        except IntegrityError:
            flash("The section could not be saved.", "error")
            return redirect(url_for("admin_edit_section", section_id=section_id))
        flash("Section updated.", "success")
        return redirect(url_for("admin_sections"))

    def delete_section(self, section_id):
        """Delete a section that nothing uses."""
        section = _repo("section").find_section(section_id)
        if section is None:
            flash("Section not found.", "error")
        elif section["enrolled"]:
            flash("Students are enrolled in this section, so it cannot be deleted.", "error")
        else:
            try:
                _repo("section").delete_section(section_id)
                flash("Section deleted.", "success")
            except IntegrityError:
                flash("This section is used in a saved schedule or an override request, "
                      "so it cannot be deleted.", "error")
        return redirect(url_for("admin_sections"))

    # ---- FR-07 ----

    def show_registration(self):
        """Show the current period, whether it is open, and the form."""
        repository = _repo("registration_period")
        return render_template(
            "admin/admin_registration.html",
            semester=_semester(),
            period=repository.find_period(_semester()),
            is_open=repository.is_registration_open(_semester(), datetime.now()),
        )

    def update_registration(self):
        """Save the start and end of the current semester's period."""
        try:
            start_at = datetime.fromisoformat(request.form.get("start_at", ""))
            end_at = datetime.fromisoformat(request.form.get("end_at", ""))
        except ValueError:
            flash("Enter a start and an end date and time.", "error")
            return redirect(url_for("admin_registration"))
        try:
            _repo("registration_period").save_period(_semester(), start_at, end_at)
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("admin_registration"))
        flash("Registration period saved.", "success")
        return redirect(url_for("admin_registration "))

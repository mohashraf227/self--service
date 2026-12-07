"""SectionRepository: the data-access layer for models/section.py."""

from repositories.base_repository import BaseRepository
from models import section as section_model


class SectionRepository(BaseRepository):
    """Give controllers one place to read and write section data."""

    def find_slots(self, section_id):
        """Return the time slots of one section."""
        return section_model.find_slots(section_id)

    def find_sections(self, semester):
        """Return the sections of a semester."""
        return section_model.find_sections(semester)

    def find_section(self, section_id):
        """Return one section, or None."""
        return section_model.find_section(section_id)

    def count_course_sections(self, course_id, semester, exclude_id=0):
        """Count other sections of a course."""
        return section_model.count_course_sections(course_id, semester, exclude_id)

    def find_clash(self, semester, instructor, room, slots, exclude_id=0):
        """Return a clashing section, or None."""
        return section_model.find_clash(semester, instructor, room, slots, exclude_id)

    def add_section(self, course_id, instructor, room, capacity, semester, slots):
        """Insert a section."""
        return section_model.add_section(course_id, instructor, room, capacity, semester, slots)

    def update_section(self, section_id, course_id, instructor, room, capacity, semester, slots):
        """Save a section."""
        return section_model.update_section(section_id, course_id, instructor, room, capacity, semester, slots)

    def delete_section(self, section_id):
        """Delete a section."""
        return section_model.delete_section(section_id)

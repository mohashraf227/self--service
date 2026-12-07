"""PrerequisiteRepository: the data-access layer for models/prerequisite.py."""

from repositories.base_repository import BaseRepository
from models import prerequisite as prerequisite_model


class PrerequisiteRepository(BaseRepository):
    """Give controllers one place to read and write prerequisite data."""

    def find_prerequisites(self, course_id):
        """Return the prerequisite courses of one course."""
        return prerequisite_model.find_prerequisites(course_id)

    def find_cycle_path(self, course_id, prereq_id):
        """Return the circle a new pair would close, or None."""
        return prerequisite_model.find_cycle_path(course_id, prereq_id)

    def add_prerequisite(self, course_id, prereq_id):
        """Insert one pair."""
        return prerequisite_model.add_prerequisite(course_id, prereq_id)

    def delete_prerequisite(self, course_id, prereq_id):
        """Remove one pair."""
        return prerequisite_model.delete_prerequisite(course_id, prereq_id)

"""RegistrationPeriodRepository: the data-access layer for models/registration_period.py."""

from repositories.base_repository import BaseRepository
from models import registration_period as period_model


class RegistrationPeriodRepository(BaseRepository):
    """Give controllers one place to read and write registration period data."""

    def find_period(self, semester):
        """Return the period of a semester, or None."""
        return period_model.find_period(semester)

    def save_period(self, semester, start_at, end_at):
        """Create or replace a period."""
        return period_model.save_period(semester, start_at, end_at)

    def is_registration_open(self, semester, now):
        """Return True inside the period."""
        return period_model.is_registration_open(semester, now)

"""Repository Factory: return the repository for a given name."""

# Mohamed: FR-05 to FR-07
from repositories.prerequisite_repository import PrerequisiteRepository
from repositories.section_repository import SectionRepository
from repositories.registration_period_repository import RegistrationPeriodRepository
from repositories.user_repository import UserRepository
from repositories.course_repository import CourseRepository
from repositories.grade_repository import GradeRepository
from repositories.override_repository import OverrideRepository
from repositories.password_reset_repository import PasswordResetRepository
from repositories.ta_course_request_repository import TaCourseRequestRepository
from repositories.academic_record_repository import AcademicRecordRepository


class RepositoryFactory:
    """Create repositories by name so controllers do not import each one."""

    _repositories = {
        # Mohamed: FR-05 to FR-07
        "prerequisite": PrerequisiteRepository,
        "section": SectionRepository,
        "registration_period": RegistrationPeriodRepository,
        "user": UserRepository,
        "course": CourseRepository,
        "grade": GradeRepository,
        "override": OverrideRepository,
        "password_reset": PasswordResetRepository,
        "ta_request": TaCourseRequestRepository,
        "academic_record": AcademicRecordRepository,
    }

    @classmethod
    def get_repository(cls, repo_type):
        """Return a new repository for repo_type, or raise ValueError if unknown."""
        try:
            return cls._repositories[repo_type]()
        except KeyError:
            raise ValueError(f"Unknown repository type: {repo_type}") from None

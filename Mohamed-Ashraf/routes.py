from controllers.access_guard import require_accepted_ta, require_role
from controllers.admin_controller import AdminController
from controllers.auth_controller import AuthController
from controllers.catalog_admin_controller import CatalogAdminController
from controllers.course_controller import CourseController
from controllers.degree_progress_controller import DegreeProgressController
from controllers.doctor_controller import DoctorController
from controllers.grade_controller import GradeController
from controllers.gpa_controller import GpaController
from controllers.override_controller import AdvisorController, StudentEnrollmentController
from controllers.profile_controller import ProfileController
from controllers.ta_controller import TaController

ALL_ROLES = ("admin", "advisor", "student", "ta", "doctor")
CATALOG_ROLES = ("admin", "student", "ta", "doctor")  # an advisor has no catalog page
ADMIN_ONLY = ("admin",)
ADVISOR_ONLY = ("advisor",)
STUDENT_ONLY = ("student",)
TA_ONLY = ("ta",)
DOCTOR_ONLY = ("doctor",)


def register_routes(app):
    """Attach every URL route to its controller method."""
    auth = AuthController()
    profile = ProfileController()
    course = CourseController()
    gpa = GpaController()
    progress = DegreeProgressController()
    ta = TaController()
    doctor = DoctorController()
    admin = AdminController()
    grades = GradeController()
    enrollment = StudentEnrollmentController()
    advisor = AdvisorController()
    what_if_view = require_role(*STUDENT_ONLY)(gpa.handle_what_if)

    app.add_url_rule("/", "home", auth.handle_login, methods=["GET", "POST"])
    app.add_url_rule("/register", "register", auth.handle_register, methods=["GET", "POST"])
    app.add_url_rule("/login", "login", auth.handle_login, methods=["GET", "POST"])
    app.add_url_rule(
        "/password-reset", "password_reset_request",
        auth.handle_password_reset_request, methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/change-password", "change_password", auth.handle_change_password,
        methods=["GET", "POST"],
    )
    app.add_url_rule("/logout", "logout", auth.handle_logout, methods=["POST"])
    app.add_url_rule(
        "/dashboard", "dashboard", require_role(*ALL_ROLES)(auth.show_dashboard)
    )
    app.add_url_rule(
        "/profile", "profile", require_role(*ALL_ROLES)(profile.show_profile)
    )
    app.add_url_rule(
        "/profile/update",
        "profile_update",
        require_role(*ALL_ROLES)(profile.handle_profile_update),
        methods=["POST"],
    )
    app.add_url_rule(
        "/course-catalog",
        "course_catalog",
        require_role(*CATALOG_ROLES)(course.search_courses),
    )

    # GPA and degree progress (students only)
    app.add_url_rule(
        "/semester-gpa",
        "semester_gpa",
        require_role(*STUDENT_ONLY)(gpa.show_semester_gpa),
    )
    app.add_url_rule("/gpa/cumulative", "cumulative_gpa", what_if_view, methods=["GET"])
    app.add_url_rule(
        "/gpa/what-if", "what_if_gpa", what_if_view, methods=["GET", "POST"]
    )
    app.add_url_rule(
        "/degree-progress",
        "degree_progress",
        require_role(*STUDENT_ONLY)(progress.show_degree_progress_page),
    )

    # TA course requests (TA only)
    app.add_url_rule(
        "/ta/course-requests",
        "ta_course_requests",
        require_role(*TA_ONLY)(ta.show_course_requests),
    )
    # A pending TA cannot open this page: it needs one accepted request.
    app.add_url_rule(
        "/ta/my-courses",
        "ta_my_courses",
        require_role(*TA_ONLY)(require_accepted_ta(ta.show_my_courses)),
    )
    app.add_url_rule(
        "/ta/course-requests/send",
        "ta_submit_course_requests",
        require_role(*TA_ONLY)(ta.submit_course_requests),
        methods=["POST"],
    )

    # Doctor decisions on TA requests (doctor only)
    app.add_url_rule(
        "/doctor/requests",
        "doctor_requests",
        require_role(*DOCTOR_ONLY)(doctor.show_requests),
    )
    app.add_url_rule(
        "/doctor/requests/<int:request_id>/decision",
        "doctor_decide_request",
        require_role(*DOCTOR_ONLY)(doctor.decide_request),
        methods=["POST"],
    )

    # Course grades: TA enters coursework, doctor enters final and letter, student reads
    app.add_url_rule("/ta/grades", "ta_grades", require_role(*TA_ONLY)(require_accepted_ta(grades.ta_courses)))
    app.add_url_rule(
        "/ta/grades/<int:course_id>", "ta_grades_course",
        require_role(*TA_ONLY)(require_accepted_ta(grades.ta_course_students)),
    )
    app.add_url_rule(
        "/ta/grades/<int:course_id>/save", "ta_grades_save",
        require_role(*TA_ONLY)(require_accepted_ta(grades.ta_save_coursework)), methods=["POST"],
    )
    app.add_url_rule("/doctor/grades", "doctor_grades", require_role(*DOCTOR_ONLY)(grades.doctor_courses))
    app.add_url_rule(
        "/doctor/grades/<int:course_id>", "doctor_grades_course",
        require_role(*DOCTOR_ONLY)(grades.doctor_course_students),
    )
    app.add_url_rule(
        "/doctor/grades/<int:course_id>/<int:student_id>", "doctor_grades_submit",
        require_role(*DOCTOR_ONLY)(grades.doctor_submit), methods=["POST"],
    )
    app.add_url_rule("/my-grades", "my_grades", require_role(*STUDENT_ONLY)(grades.student_grades))

    # Enrollment and override requests (student), review (advisor)
    app.add_url_rule(
        "/enroll", "enroll_page", require_role(*STUDENT_ONLY)(enrollment.show_sections)
    )
    app.add_url_rule(
        "/enroll/<int:section_id>", "enroll_section",
        require_role(*STUDENT_ONLY)(enrollment.enroll), methods=["POST"],
    )
    app.add_url_rule(
        "/overrides/<int:section_id>", "submit_override",
        require_role(*STUDENT_ONLY)(enrollment.submit_override), methods=["POST"],
    )
    app.add_url_rule(
        "/advisor/requests", "advisor_requests",
        require_role(*ADVISOR_ONLY)(advisor.show_requests),
    )
    app.add_url_rule(
        "/advisor/requests/<int:request_id>/decision", "advisor_decide",
        require_role(*ADVISOR_ONLY)(advisor.decide), methods=["POST"],
    )

    # Admin: accounts, password resets, courses
    def admin_rule(path, name, view, methods=None):
        app.add_url_rule(path, name, require_role(*ADMIN_ONLY)(view), methods=methods or ["GET"])

    admin_rule("/admin/users", "admin_users", admin.show_users)
    admin_rule("/admin/users/create", "admin_create_user", admin.create_user, ["POST"])
    admin_rule("/admin/users/<int:user_id>/status", "admin_user_status", admin.change_status, ["POST"])
    admin_rule("/admin/password-resets", "admin_resets", admin.show_reset_requests)
    admin_rule("/admin/password-resets/<int:request_id>/issue", "admin_issue_reset", admin.issue_reset, ["POST"])
    admin_rule("/admin/courses", "admin_courses", admin.show_courses)
    admin_rule("/admin/courses/create", "admin_create_course", admin.create_course, ["POST"])
    admin_rule("/admin/courses/<int:course_id>/edit", "admin_edit_course", admin.show_edit_course)
    admin_rule("/admin/courses/<int:course_id>/update", "admin_update_course", admin.update_course, ["POST"])
    admin_rule("/admin/courses/<int:course_id>/delete", "admin_delete_course", admin.delete_course, ["POST"])

    # ---- Mohamed: FR-05 prerequisites, FR-06 sections, FR-07 registration period ----
    catalog = CatalogAdminController()
    admin_rule("/admin/prerequisites", "admin_prerequisites", catalog.show_prerequisites)
    admin_rule("/admin/prerequisites/create", "admin_create_prerequisite", catalog.create_prerequisite, ["POST"])
    admin_rule("/admin/prerequisites/<int:course_id>/<int:prereq_id>/delete", "admin_delete_prerequisite",
               catalog.delete_prerequisite, ["POST"])
    admin_rule("/admin/sections", "admin_sections", catalog.show_sections)
    admin_rule("/admin/sections/create", "admin_create_section", catalog.create_section, ["POST"])
    admin_rule("/admin/sections/<int:section_id>/edit", "admin_edit_section", catalog.show_edit_section)
    admin_rule("/admin/sections/<int:section_id>/update", "admin_update_section", catalog.update_section, ["POST"])
    admin_rule("/admin/sections/<int:section_id>/delete", "admin_delete_section", catalog.delete_section, ["POST"])
    admin_rule("/admin/registration", "admin_registration", catalog.show_registration)
    admin_rule("/admin/registration/save", "admin_update_registration", catalog.update_registration, ["POST"])

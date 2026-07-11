"""Input preflight validation for timetabling runs."""

from __future__ import annotations

from config import BLOCKED_WEEKS, DEFAULT_COMMON_MODULE_FILE
from data.loader import CommonModuleRule, load_common_module_rules
from data.models import Course, Room
from engine.constraint_checker import is_online_course
from engine.guarded_generation import QuarantinedRequirement, source_ref
from engine.remarks_interpreter import course_remark_requirements
from engine.resource_audit import audit_resources, resource_audit_issues

VALID_ROOM_TYPES = {"physical", "virtual"}


def _issue(
    severity: str,
    entity_type: str,
    entity_id: str,
    issue: str,
    recommendation: str,
    *,
    issue_code: str = "",
    disposition: str = "report",
    course: Course | None = None,
) -> dict[str, str]:
    """Build one preflight issue row."""
    row = {
        "severity": severity,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "issue": issue,
        "recommendation": recommendation,
        "issue_code": issue_code,
        "disposition": disposition,
    }
    if course is not None:
        row.update(
            {
                "source_file": course.source_file,
                "source_sheet": course.source_sheet,
                "source_row": str(course.source_row or ""),
            }
        )
    return row


def _course_id(course: Course) -> str:
    """Return a readable course identifier."""
    return course.module_code.strip() or "<missing module_code>"


def _is_valid_delivery_mode(course: Course) -> bool:
    """Return True when delivery mode maps to online or face-to-face."""
    mode = course.delivery_mode.strip().lower()
    if not mode:
        return False
    online_markers = ["online", "virtual", "async", "e-learning"]
    f2f_markers = ["f2f", "face", "physical", "in-person", "campus"]
    return any(marker in mode for marker in online_markers + f2f_markers)


def _has_virtual_room(rooms: list[Room]) -> bool:
    """Return True when a virtual room is available."""
    return any(room.room_type == "virtual" for room in rooms)


def _has_suitable_physical_room(course: Course, rooms: list[Room]) -> bool:
    """Return True when at least one physical room can fit the course."""
    return any(room.room_type == "physical" and room.capacity >= course.class_size for room in rooms)


def _multi_code_common_rule(course: Course, rules: list[CommonModuleRule]) -> CommonModuleRule | None:
    """Return an unsupported multi-code common rule affecting this course."""
    module_code = course.module_code.strip().upper()
    return next(
        (
            rule
            for rule in rules
            if module_code in rule.module_codes and len(rule.module_codes) > 1
        ),
        None,
    )


def validate_course(
    course: Course,
    rooms: list[Room],
    common_module_rules: list[CommonModuleRule] | None = None,
) -> list[dict[str, str]]:
    """Validate one course and classify safe pre-scheduling treatment."""
    issues: list[dict[str, str]] = []
    entity_id = _course_id(course)
    structural_checks = [
        (not course.module_code.strip(), "MISSING_MODULE_CODE", "Missing module_code", "Enter a module code."),
        (not course.activity.strip(), "MISSING_ACTIVITY", "Missing activity", "Enter an activity or class type."),
        (course.class_size <= 0, "INVALID_CLASS_SIZE", "Class size is not positive", "Enter a class size greater than 0."),
        (course.duration_hrs <= 0, "INVALID_DURATION", "Duration is not positive", "Enter a duration greater than 0."),
        (not course.teaching_weeks, "MISSING_TEACHING_WEEKS", "Teaching weeks are empty", "Enter at least one teaching week."),
        (not _is_valid_delivery_mode(course), "INVALID_DELIVERY_MODE", "Invalid delivery_mode", "Use a recognised online or face-to-face mode."),
    ]
    for failed, code, message, recommendation in structural_checks:
        if failed:
            issues.append(
                _issue(
                    "error", "course", entity_id, message, recommendation,
                    issue_code=code, disposition="quarantine", course=course,
                )
            )

    rules = common_module_rules if common_module_rules is not None else load_common_module_rules(DEFAULT_COMMON_MODULE_FILE)
    multi_code_rule = _multi_code_common_rule(course, rules) if course.is_common_module else None
    if multi_code_rule is not None:
        issues.append(
            _issue(
                "error",
                "course",
                entity_id,
                "Common module uses multiple module codes without an authoritative Template 2 shared-code mapping",
                "Approve a shared module-code mapping before automatic scheduling.",
                issue_code="COMMON_MULTI_CODE_MAPPING_REQUIRED",
                disposition="quarantine",
                course=course,
            )
        )

    if _is_valid_delivery_mode(course):
        if is_online_course(course) and not _has_virtual_room(rooms):
            issues.append(
                _issue(
                    "error",
                    "course",
                    entity_id,
                    "Online course has no virtual room",
                    "Add a virtual room.",
                    issue_code="NO_VIRTUAL_ROOM",
                    disposition="resource",
                    course=course,
                )
            )
        elif not is_online_course(course) and course.class_size > 0 and not _has_suitable_physical_room(course, rooms):
            issues.append(
                _issue(
                    "error", "course", entity_id,
                    "Face-to-face course has no physical room with enough capacity",
                    "Add a larger physical room or retain the requirement as an unscheduled resource exception.",
                    issue_code="NO_SUITABLE_PHYSICAL_ROOM", disposition="resource", course=course,
                )
            )

    remark_requirements = course_remark_requirements(course)
    if remark_requirements.needs_manual_review:
        issues.append(
            _issue(
                "warning", "course", entity_id, "Remark requires manual review",
                remark_requirements.review_reason or "Review the free-text scheduling remark.",
                issue_code="REMARK_MANUAL_REVIEW", disposition="warning", course=course,
            )
        )
    return issues


def validate_courses(
    courses: list[Course],
    rooms: list[Room],
    common_module_rules: list[CommonModuleRule] | None = None,
) -> list[dict[str, str]]:
    """Validate course fields and room availability before scheduling."""
    rules = common_module_rules if common_module_rules is not None else load_common_module_rules(DEFAULT_COMMON_MODULE_FILE)
    return [issue for course in courses for issue in validate_course(course, rooms, rules)]


def _preflight_quarantine(course: Course, issues: list[dict[str, str]]) -> QuarantinedRequirement:
    """Build one traceable quarantine from course-level input errors."""
    reference = source_ref(course.source_file, course.source_sheet, course.source_row or "")
    weeks = tuple(week for week in course.teaching_weeks if week not in BLOCKED_WEEKS)
    return QuarantinedRequirement(
        requirement_id=reference,
        source_file=course.source_file,
        source_sheet=course.source_sheet,
        source_row=course.source_row or "",
        programme_year=course.prog_yr,
        module_code=course.module_code,
        activity=course.activity,
        teaching_weeks=tuple(course.teaching_weeks),
        disposition_reason="; ".join(dict.fromkeys(issue["issue"] for issue in issues)),
        issue_codes=tuple(dict.fromkeys(issue["issue_code"] for issue in issues if issue.get("issue_code"))),
        affected_occurrences=len(weeks),
        original_values={
            "programme/year": course.prog_yr,
            "module_code": course.module_code,
            "activity": course.activity,
            "class_size": course.class_size,
            "delivery_mode": course.delivery_mode,
            "teaching_weeks": list(course.teaching_weeks),
        },
    )


def partition_preflight_courses(
    courses: list[Course],
    rooms: list[Room],
    common_module_rules: list[CommonModuleRule] | None = None,
) -> tuple[list[Course], list[QuarantinedRequirement], list[dict[str, str]]]:
    """Separate valid courses from safely isolated input quarantines."""
    rules = common_module_rules if common_module_rules is not None else load_common_module_rules(DEFAULT_COMMON_MODULE_FILE)
    valid: list[Course] = []
    quarantined: list[QuarantinedRequirement] = []
    all_issues: list[dict[str, str]] = []
    for course in courses:
        issues = validate_course(course, rooms, rules)
        all_issues.extend(issues)
        quarantine_issues = [issue for issue in issues if issue.get("disposition") == "quarantine"]
        if quarantine_issues:
            quarantined.append(_preflight_quarantine(course, quarantine_issues))
        else:
            valid.append(course)
    return valid, quarantined, all_issues


def validate_rooms(rooms: list[Room]) -> list[dict[str, str]]:
    """Validate room fields before scheduling."""
    issues: list[dict[str, str]] = []
    for room in rooms:
        entity_id = room.room_id.strip() or "<missing room_id>"
        if room.capacity <= 0:
            issues.append(_issue("error", "room", entity_id, "Room capacity is not positive", "Enter a room capacity greater than 0."))
        if room.room_type not in VALID_ROOM_TYPES:
            issues.append(_issue("error", "room", entity_id, "Invalid room_type", "Use room_type 'physical' or 'virtual'."))
    return issues


def run_preflight_checks(courses: list[Course], rooms: list[Room]) -> list[dict[str, str]]:
    """Run all preflight checks and return issue rows."""
    audit = audit_resources(courses, rooms)
    return validate_courses(courses, rooms) + validate_rooms(rooms) + resource_audit_issues(audit, courses, rooms)

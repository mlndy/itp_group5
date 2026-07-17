"""Input preflight validation for timetabling runs."""

from __future__ import annotations

import re

from config import BLOCKED_WEEKS, DEFAULT_COMMON_MODULE_FILE
from data.loader import CommonModuleRule, KNOWN_PROGRAMME_CODES, load_common_module_rules
from data.models import Course, Room
from engine.constraint_checker import course_groups, is_online_course
from engine.guarded_generation import QuarantinedRequirement, source_ref
from engine.programme_year import (
    canonical_programme_year,
    canonical_programme_year_from_source,
    normalise_group_id,
    normalise_programme_year,
)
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


def _programme_year_format_issue(course: Course) -> dict[str, str] | None:
    """Return a warning when a safe programme/year label is non-canonical."""
    raw_value = course.prog_yr.strip()
    canonical = canonical_programme_year(raw_value)
    standardised = normalise_group_id(raw_value)
    if not canonical or normalise_programme_year(raw_value) == standardised:
        return None
    return _issue(
        "warning",
        "course",
        _course_id(course),
        f"Programme/year label '{raw_value}' will be standardised to '{standardised}' for constraint checks",
        f"Prefer the canonical programme/year format '{standardised}' in the consolidated input.",
        issue_code="PROGRAMME_YEAR_FORMAT_NORMALISED",
        disposition="warning",
        course=course,
    )


def _group_identity_issues(course: Course) -> list[dict[str, str]]:
    """Report safe group-label normalisation and programme/year mismatches."""
    issues: list[dict[str, str]] = []
    course_identity = canonical_programme_year_from_source(course.prog_yr, course.source_file)
    seen: dict[str, list[str]] = {}
    for raw_group in course.group_ids:
        raw_value = str(raw_group or "").strip()
        if not raw_value:
            continue
        explicit_programmes = {
            token
            for token in re.findall(r"[A-Z][A-Z0-9]*", raw_value.upper())
            if token in KNOWN_PROGRAMME_CODES
        }
        shared_groups = course_groups(course) if len(explicit_programmes) > 1 else set()
        if len(explicit_programmes) > 1 and len(shared_groups) > 1:
            issues.append(
                _issue(
                    "warning",
                    "course",
                    _course_id(course),
                    f"Shared group label '{raw_value}' will be checked as {', '.join(sorted(shared_groups))}",
                    "Confirm that all listed programme-years attend the same activity.",
                    issue_code="SHARED_GROUP_EXPANDED",
                    disposition="warning",
                    course=course,
                )
            )
            continue
        all_years = re.fullmatch(r"(?:Y|YR)\s*[1-9](?:\s*/\s*[1-9])+", raw_value.upper())
        expanded_groups = course_groups(course) if all_years else set()
        if all_years and len(expanded_groups) > 1:
            issues.append(
                _issue(
                    "warning",
                    "course",
                    _course_id(course),
                    f"All-year group label '{raw_value}' will be checked as {', '.join(sorted(expanded_groups))}",
                    "Confirm that the module is intended for every listed year; keep the source shorthand for traceability.",
                    issue_code="ALL_YEARS_GROUP_EXPANDED",
                    disposition="warning",
                    course=course,
                )
            )
            continue
        standardised = normalise_group_id(raw_value)
        seen.setdefault(standardised.casefold(), []).append(raw_value)
        legacy = normalise_programme_year(raw_value)
        if standardised != legacy:
            issues.append(
                _issue(
                    "warning",
                    "course",
                    _course_id(course),
                    f"Group label '{raw_value}' will be standardised to '{standardised}' for constraint checks",
                    f"Prefer the canonical group format '{standardised}' in the consolidated input.",
                    issue_code="GROUP_ID_FORMAT_NORMALISED",
                    disposition="warning",
                    course=course,
                )
            )
        group_identity = canonical_programme_year_from_source(standardised, course.source_file) or canonical_programme_year(standardised)
        if not group_identity:
            group_parts = standardised.split("/")
            group_identity = "/".join(group_parts[:2]) if len(group_parts) >= 2 else ""
            if any(character.isdigit() for character in raw_value):
                ambiguous_is_blocking = not course.is_common_module
                issues.append(
                    _issue(
                        "error" if ambiguous_is_blocking else "warning",
                        "course",
                        _course_id(course),
                        f"Group label '{raw_value}' has no unambiguous programme/year identity",
                        "Confirm the programme, year and subgroup explicitly before scheduling.",
                        issue_code="AMBIGUOUS_GROUP_IDENTITY",
                        disposition="quarantine" if ambiguous_is_blocking else "warning",
                        course=course,
                    )
                )
        if course_identity and group_identity and course_identity != group_identity:
            issues.append(
                _issue(
                    "error",
                    "course",
                    _course_id(course),
                    f"Group label '{raw_value}' does not match programme/year '{course.prog_yr}'",
                    "Confirm that the group belongs to the stated programme/year before scheduling.",
                    issue_code="GROUP_ID_PROGRAMME_YEAR_MISMATCH",
                    disposition="quarantine",
                    course=course,
                )
            )
    for standardised, raw_values in seen.items():
        if len(raw_values) > 1:
            issues.append(
                _issue(
                    "warning",
                    "course",
                    _course_id(course),
                    f"Multiple group labels map to the same identity '{standardised}': {', '.join(raw_values)}",
                    "Keep one canonical group label in the consolidated input and verify the source rows are not duplicated.",
                    issue_code="DUPLICATE_GROUP_IDENTITY",
                    disposition="warning",
                    course=course,
                )
            )
    return issues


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
        (not course.prog_yr.strip(), "MISSING_PROGRAMME_YEAR", "Missing programme/year", "Enter the programme and year or an approved common-module mapping."),
        (not any(value.strip() for value in [*course.staff_ids, *course.staff_names]), "MISSING_STAFF_IDENTITY", "Missing tutor identity", "Enter at least one tutor ID or tutor name before scheduling."),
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

    format_issue = _programme_year_format_issue(course)
    if format_issue is not None:
        issues.append(format_issue)
    issues.extend(_group_identity_issues(course))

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
    seen_ids: dict[str, str] = {}
    for room in rooms:
        entity_id = room.room_id.strip() or "<missing room_id>"
        room_key = " ".join(room.room_id.split()).casefold()
        if not room_key:
            issues.append(_issue("error", "room", entity_id, "Missing room_id", "Enter a unique room identifier."))
        elif room_key in seen_ids:
            issues.append(
                _issue(
                    "error",
                    "room",
                    entity_id,
                    f"Duplicate room_id; already loaded as '{seen_ids[room_key]}'",
                    "Keep one room record per physical or virtual room identifier.",
                    issue_code="DUPLICATE_ROOM_ID",
                    disposition="quarantine",
                )
            )
        else:
            seen_ids[room_key] = entity_id
        if room.capacity <= 0:
            issues.append(_issue("error", "room", entity_id, "Room capacity is not positive", "Enter a room capacity greater than 0."))
        if room.room_type not in VALID_ROOM_TYPES:
            issues.append(_issue("error", "room", entity_id, "Invalid room_type", "Use room_type 'physical' or 'virtual'."))
    return issues


def _one_edit_apart(left: str, right: str) -> bool:
    """Return True when two compact strings differ by one edit."""
    if abs(len(left) - len(right)) > 1 or left == right:
        return False
    if len(left) == len(right):
        return sum(a != b for a, b in zip(left, right, strict=False)) == 1
    shorter, longer = (left, right) if len(left) < len(right) else (right, left)
    short_index = 0
    long_index = 0
    edits = 0
    while short_index < len(shorter) and long_index < len(longer):
        if shorter[short_index] == longer[long_index]:
            short_index += 1
        else:
            edits += 1
            if edits > 1:
                return False
        long_index += 1
    return True


def possible_staff_identity_issues(courses: list[Course]) -> list[dict[str, str]]:
    """Report likely tutor-name spelling variants without merging identities."""
    names = sorted(
        {
            " ".join(str(value or "").split())
            for course in courses
            for value in [*course.staff_ids, *course.staff_names]
            if value and not any(character.isdigit() for character in str(value))
        },
        key=str.casefold,
    )
    issues: list[dict[str, str]] = []
    for index, left in enumerate(names):
        left_key = re.sub(r"[^a-z]", "", left.casefold())
        if len(left_key) < 5:
            continue
        for right in names[index + 1 :]:
            right_key = re.sub(r"[^a-z]", "", right.casefold())
            if left_key[0] != right_key[:1] or not _one_edit_apart(left_key, right_key):
                continue
            issues.append(
                _issue(
                    "warning",
                    "staff",
                    left,
                    f"Possible staff identity spelling variant: '{left}' and '{right}'",
                    "Confirm the authoritative SIS staff ID; the scheduler has not merged these names.",
                    issue_code="POSSIBLE_STAFF_IDENTITY_VARIANT",
                    disposition="warning",
                )
            )
    return issues


def run_preflight_checks(courses: list[Course], rooms: list[Room]) -> list[dict[str, str]]:
    """Run all preflight checks and return issue rows."""
    audit = audit_resources(courses, rooms)
    return (
        validate_courses(courses, rooms)
        + validate_rooms(rooms)
        + possible_staff_identity_issues(courses)
        + resource_audit_issues(audit, courses, rooms)
    )

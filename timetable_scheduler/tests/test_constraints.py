"""Unit tests for critical hard constraints."""

from __future__ import annotations

from data.models import Assignment, Course, Room, TimeSlot
from config import SOFT_RULE_ONLINE_PREFERRED_DAY, SOFT_RULE_PROGRAMME_ONLINE_DAY_SPREAD, SOFT_RULE_SHORT_CAMPUS_DAY
from engine.constraint_checker import annotate_schedule_violations, check_hard_constraints, count_hard_violations, soft_violation_breakdown


def make_course(**overrides: object) -> Course:
    """Create a small test course."""
    data = {
        "module_code": "DSC1001",
        "activity": "Tutorial",
        "prog_yr": "DSC/YR 1",
        "class_size": 30,
        "delivery_mode": "f2f",
        "teaching_weeks": [1],
        "week_pattern": "ALL",
        "staff_ids": ["S001"],
        "duration_hrs": 2,
        "is_common_module": False,
    }
    data.update(overrides)
    return Course(**data)


def test_room_capacity_violation() -> None:
    """Room capacity must be at least class size."""
    assignment = Assignment(
        course=make_course(class_size=50),
        room=Room("R1", 30, "physical"),
        timeslot=TimeSlot("Monday", "09:00", 1),
    )
    assert any("capacity" in issue.lower() for issue in check_hard_constraints(assignment, []))


def test_missing_room_id_is_a_hard_violation() -> None:
    """A scheduled row cannot be exported without an assigned room identity."""
    assignment = Assignment(
        course=make_course(),
        room=Room("", 100, "physical"),
        timeslot=TimeSlot("Monday", "09:00", 1),
    )

    assert any("room id is missing" in issue.lower() for issue in check_hard_constraints(assignment, []))


def test_same_room_cannot_satisfy_two_room_requirement_twice() -> None:
    """Duplicate room aliases must not double-count available capacity."""
    assignment = Assignment(
        course=make_course(class_size=80),
        room=Room("R1", 50, "physical"),
        additional_rooms=(Room(" r1 ", 50, "physical"),),
        timeslot=TimeSlot("Monday", "09:00", 1),
    )

    assert any("same room assigned" in issue.lower() for issue in check_hard_constraints(assignment, []))


def test_online_requires_virtual_room() -> None:
    """Online activities must use virtual rooms."""
    assignment = Assignment(
        course=make_course(delivery_mode="Online - Synchronous"),
        room=Room("R1", 100, "physical"),
        timeslot=TimeSlot("Monday", "09:00", 1),
    )
    assert any("virtual" in issue.lower() for issue in check_hard_constraints(assignment, []))


def test_f2f_cannot_use_virtual_room() -> None:
    """Face-to-face activities must not use virtual rooms."""
    assignment = Assignment(
        course=make_course(delivery_mode="f2f"),
        room=Room("ONLINE_ROOM", 9999, "virtual"),
        timeslot=TimeSlot("Monday", "09:00", 1),
    )
    assert any("virtual" in issue.lower() for issue in check_hard_constraints(assignment, []))


def test_shared_virtual_room_allows_unrelated_online_concurrency() -> None:
    """Unrelated online classes may share ONLINE_ROOM at the same time."""
    existing = [
        Assignment(
            course=make_course(module_code="DSC1001", delivery_mode="Online - Synchronous", staff_ids=["S001"], prog_yr="DSC/YR 1"),
            room=Room("ONLINE_ROOM", 9999, "virtual"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(module_code="DSC1002", delivery_mode="Online - Synchronous", staff_ids=["S002"], prog_yr="DSC/YR 2"),
        room=Room("ONLINE_ROOM", 9999, "virtual"),
        timeslot=TimeSlot("Monday", "09:00", 1),
    )

    violations = check_hard_constraints(candidate, existing)

    assert not any("room clash" in issue.lower() for issue in violations)
    assert violations == []


def test_shared_virtual_room_still_blocks_same_tutor() -> None:
    """Online classes sharing a tutor must still clash at the same time."""
    existing = [
        Assignment(
            course=make_course(module_code="DSC1001", delivery_mode="Online - Synchronous", staff_ids=["S001"], prog_yr="DSC/YR 1"),
            room=Room("ONLINE_ROOM", 9999, "virtual"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(module_code="DSC1002", delivery_mode="Online - Synchronous", staff_ids=["S001"], prog_yr="DSC/YR 2"),
        room=Room("ONLINE_ROOM", 9999, "virtual"),
        timeslot=TimeSlot("Monday", "09:00", 1),
    )

    assert any("staff clash" in issue.lower() for issue in check_hard_constraints(candidate, existing))


def test_shared_virtual_room_still_blocks_same_student_group() -> None:
    """Online classes sharing a student group must still clash at the same time."""
    existing = [
        Assignment(
            course=make_course(module_code="DSC1001", delivery_mode="Online - Synchronous", staff_ids=["S001"], prog_yr="DSC/YR 1"),
            room=Room("ONLINE_ROOM", 9999, "virtual"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(module_code="DSC1002", delivery_mode="Online - Synchronous", staff_ids=["S002"], prog_yr="DSC/YR 1"),
        room=Room("ONLINE_ROOM", 9999, "virtual"),
        timeslot=TimeSlot("Monday", "09:00", 1),
    )

    assert any("student group clash" in issue.lower() for issue in check_hard_constraints(candidate, existing))


def test_student_group_clash_normalises_compact_programme_year_labels() -> None:
    """Equivalent EPE/1 and EPE/Y1 labels must identify the same cohort."""
    existing = [
        Assignment(
            course=make_course(
                module_code="ENG1008",
                delivery_mode="Online - Synchronous",
                prog_yr="EDE/Y1 / EPE/Y1",
                group_ids=["EDE/Y1", "EPE/Y1"],
            ),
            room=Room("ONLINE_ROOM", 9999, "virtual"),
            timeslot=TimeSlot("Tuesday", "13:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(
            module_code="EPE1001",
            delivery_mode="f2f",
            prog_yr="EPE/1",
            group_ids=["EPE/1"],
        ),
        room=Room("R1", 100, "physical"),
        timeslot=TimeSlot("Tuesday", "13:00", 1),
    )

    assert any("student group clash" in issue.lower() for issue in check_hard_constraints(candidate, existing))


def test_student_subgroups_remain_distinct_after_programme_year_normalisation() -> None:
    """Normalisation must not merge separate parallel subgroups."""
    existing = [
        Assignment(
            course=make_course(group_ids=["EPE/Y1/P1"]),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Tuesday", "13:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(group_ids=["EPE/Y1/P2"]),
        room=Room("R2", 100, "physical"),
        timeslot=TimeSlot("Tuesday", "13:00", 1),
    )

    assert not any("student group clash" in issue.lower() for issue in check_hard_constraints(candidate, existing))


def test_parent_cohort_clashes_with_explicit_subgroup() -> None:
    """A whole-cohort class must block each explicit subgroup at the same time."""
    existing = [
        Assignment(
            course=make_course(group_ids=["EPE/Y1/P1"]),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Tuesday", "13:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(group_ids=["EPE/1"]),
        room=Room("R2", 100, "physical"),
        timeslot=TimeSlot("Tuesday", "13:00", 1),
    )

    assert any("student group clash" in issue.lower() for issue in check_hard_constraints(candidate, existing))


def test_verbose_fixed_group_label_matches_parent_cohort() -> None:
    """Descriptive fixed labels must still retain their programme/year parent."""
    existing = [
        Assignment(
            course=make_course(group_ids=["EPE Y1 - 80 pax/P1 - EPE"]),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Tuesday", "13:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(group_ids=["EPE/Y1"]),
        room=Room("R2", 100, "physical"),
        timeslot=TimeSlot("Tuesday", "13:00", 1),
    )

    assert any("student group clash" in issue.lower() for issue in check_hard_constraints(candidate, existing))


def test_all_year_shorthand_expands_when_module_evidence_is_unambiguous() -> None:
    """A module labelled YR1/2/3 must block each evidenced programme year."""
    existing = [
        Assignment(
            course=make_course(
                module_code="DSC3002A",
                prog_yr="YR1/2/3",
                group_ids=["YR1/2/3"],
            ),
            room=Room("R1", 300, "physical"),
            timeslot=TimeSlot("Tuesday", "13:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(module_code="DSC1001", prog_yr="DSC/Y1", group_ids=["DSC/Y2"]),
        room=Room("R2", 300, "physical"),
        timeslot=TimeSlot("Tuesday", "13:00", 1),
    )

    assert any("student group clash" in issue.lower() for issue in check_hard_constraints(candidate, existing))


def test_explicit_shared_programme_label_blocks_each_listed_cohort() -> None:
    """A shared EEE/ISE Year 1 activity must reserve both cohorts."""
    existing = [
        Assignment(
            course=make_course(
                module_code="ENG1103",
                prog_yr="EEE and ISE CBE/Yr 1",
                group_ids=["EEE and ISE CBE/Yr 1"],
            ),
            room=Room("R1", 200, "physical"),
            timeslot=TimeSlot("Tuesday", "13:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(module_code="ISE1001", prog_yr="ISE/Y1", group_ids=["ISE/Y1"]),
        room=Room("R2", 100, "physical"),
        timeslot=TimeSlot("Tuesday", "13:00", 1),
    )

    assert any("student group clash" in issue.lower() for issue in check_hard_constraints(candidate, existing))


def test_staff_clash_normalises_case_and_spacing() -> None:
    """Formatting differences in tutor identifiers must not hide a clash."""
    existing = [
        Assignment(
            course=make_course(staff_ids=["Lee  Kwee Hiong"]),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Tuesday", "13:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(staff_ids=["LEE KWEE HIONG"], prog_yr="DSC/Y2"),
        room=Room("R2", 100, "physical"),
        timeslot=TimeSlot("Tuesday", "13:00", 1),
    )

    assert any("staff clash" in issue.lower() for issue in check_hard_constraints(candidate, existing))


def test_name_only_tutors_still_create_staff_clashes() -> None:
    """Tutor names must remain enforceable when institutional IDs are missing."""
    existing = [
        Assignment(
            course=make_course(staff_ids=[], staff_names=["Mark Teo Ching Leong"]),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Tuesday", "13:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(staff_ids=[], staff_names=["MARK  TEO CHING LEONG"], prog_yr="DSC/Y2"),
        room=Room("R2", 100, "physical"),
        timeslot=TimeSlot("Tuesday", "13:00", 1),
    )

    assert any("staff clash" in issue.lower() for issue in check_hard_constraints(candidate, existing))


def test_room_clash_violation() -> None:
    """Two classes cannot use the same room at overlapping times."""
    existing = [
        Assignment(
            course=make_course(module_code="DSC1001"),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(module_code="DSC1002", staff_ids=["S002"], prog_yr="DSC/YR 2"),
        room=Room("R1", 100, "physical"),
        timeslot=TimeSlot("Monday", "10:00", 1),
    )
    assert any("room clash" in issue.lower() for issue in check_hard_constraints(candidate, existing))


def test_staff_clash_violation() -> None:
    """A tutor cannot teach two overlapping classes."""
    existing = [
        Assignment(
            course=make_course(module_code="DSC1001", staff_ids=["S001"], prog_yr="DSC/YR 1"),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(module_code="DSC1002", staff_ids=["S001"], prog_yr="DSC/YR 2"),
        room=Room("R2", 100, "physical"),
        timeslot=TimeSlot("Monday", "10:00", 1),
    )
    assert any("staff clash" in issue.lower() for issue in check_hard_constraints(candidate, existing))


def test_student_group_clash_violation() -> None:
    """A student group cannot attend overlapping classes."""
    existing = [
        Assignment(
            course=make_course(module_code="DSC1001", staff_ids=["S001"], prog_yr="DSC/YR 1"),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(module_code="DSC1002", staff_ids=["S002"], prog_yr="DSC/YR 1"),
        room=Room("R2", 100, "physical"),
        timeslot=TimeSlot("Monday", "10:00", 1),
    )
    assert any("student group clash" in issue.lower() for issue in check_hard_constraints(candidate, existing))


def test_wednesday_afternoon_blocked() -> None:
    """Wednesday classes from 13:00 are blocked."""
    assignment = Assignment(
        course=make_course(),
        room=Room("R1", 100, "physical"),
        timeslot=TimeSlot("Wednesday", "13:00", 1),
    )
    assert any("blocked" in issue.lower() for issue in check_hard_constraints(assignment, []))


def test_friday_lunch_blocked() -> None:
    """Friday 12:00 to 14:00 is blocked."""
    assignment = Assignment(
        course=make_course(),
        room=Room("R1", 100, "physical"),
        timeslot=TimeSlot("Friday", "12:00", 1),
    )
    assert any("blocked" in issue.lower() for issue in check_hard_constraints(assignment, []))


def test_exactly_four_consecutive_group_hours_are_allowed() -> None:
    """Two back-to-back two-hour classes should remain feasible."""
    existing = [
        Assignment(
            course=make_course(module_code="ENG1001", duration_hrs=2, staff_ids=["S001"]),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(module_code="ENG1002", duration_hrs=2, staff_ids=["S002"]),
        room=Room("R2", 100, "physical"),
        timeslot=TimeSlot("Monday", "11:00", 1),
    )

    violations = check_hard_constraints(candidate, existing)

    assert not any("consecutive teaching hours" in issue.lower() for issue in violations)


def test_fifth_consecutive_group_hour_is_a_hard_violation() -> None:
    """A group must receive a break before teaching continues beyond four hours."""
    existing = [
        Assignment(
            course=make_course(module_code="ENG1001", duration_hrs=2, staff_ids=["S001"]),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        ),
        Assignment(
            course=make_course(module_code="ENG1002", duration_hrs=2, staff_ids=["S002"]),
            room=Room("R2", 100, "physical"),
            timeslot=TimeSlot("Monday", "11:00", 1),
        ),
    ]
    candidate = Assignment(
        course=make_course(module_code="ENG1003", activity="Quiz", duration_hrs=1, staff_ids=["S003"]),
        room=Room("R3", 100, "physical"),
        timeslot=TimeSlot("Monday", "13:00", 1),
    )

    violations = check_hard_constraints(candidate, existing)

    assert any("5 consecutive teaching hours" in issue.lower() for issue in violations)


def test_group_can_continue_after_one_hour_break() -> None:
    """A one-hour gap resets the continuous teaching-hour count."""
    existing = [
        Assignment(
            course=make_course(module_code="ENG1001", duration_hrs=2, staff_ids=["S001"]),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        ),
        Assignment(
            course=make_course(module_code="ENG1002", duration_hrs=2, staff_ids=["S002"]),
            room=Room("R2", 100, "physical"),
            timeslot=TimeSlot("Monday", "11:00", 1),
        ),
    ]
    candidate = Assignment(
        course=make_course(module_code="ENG1003", duration_hrs=2, staff_ids=["S003"]),
        room=Room("R3", 100, "physical"),
        timeslot=TimeSlot("Monday", "14:00", 1),
    )

    violations = check_hard_constraints(candidate, existing)

    assert not any("consecutive teaching hours" in issue.lower() for issue in violations)
    assert not any("no free lunch block" in issue.lower() for issue in violations)


def test_parent_cohort_hours_count_towards_subgroup_limit() -> None:
    """A subgroup cannot exceed four hours after attending parent-cohort classes."""
    existing = [
        Assignment(
            course=make_course(module_code="EPE1001", duration_hrs=4, group_ids=["EPE/Y1"], staff_ids=["S001"]),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        )
    ]
    candidate = Assignment(
        course=make_course(
            module_code="EPE1002",
            activity="Quiz",
            duration_hrs=1,
            group_ids=["EPE/Y1/P1"],
            staff_ids=["S002"],
        ),
        room=Room("R2", 100, "physical"),
        timeslot=TimeSlot("Monday", "13:00", 1),
    )

    violations = check_hard_constraints(candidate, existing)

    assert any("5 consecutive teaching hours" in issue.lower() for issue in violations)


def test_scheduler_moves_fifth_hour_after_a_break(monkeypatch) -> None:
    """The fast scheduler should choose a later slot after four continuous hours."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00", "11:00", "13:00", "14:00"])
    courses = [
        make_course(module_code="ENG1001", duration_hrs=2, staff_ids=["S001"]),
        make_course(module_code="ENG1002", duration_hrs=2, staff_ids=["S002"]),
        make_course(module_code="ENG1003", activity="Quiz", duration_hrs=1, staff_ids=["S003"]),
    ]
    rooms = [Room("R1", 100, "physical"), Room("R2", 100, "physical"), Room("R3", 100, "physical")]

    schedule = scheduler.generate_schedule(courses, rooms, allow_weekly_fallback=False)
    scheduled = [item for item in schedule if item.timeslot is not None]

    assert len(scheduled) == 3
    assert {item.timeslot.start_time for item in scheduled} == {"09:00", "11:00", "14:00"}
    assert count_hard_violations(schedule) == 0


def test_odd_week_course_not_even_week() -> None:
    """Odd-week activities cannot be scheduled in an even week."""
    assignment = Assignment(
        course=make_course(teaching_weeks=[1, 3, 5], week_pattern="ODD"),
        room=Room("R1", 100, "physical"),
        timeslot=TimeSlot("Monday", "09:00", 2),
    )
    assert any("odd-week" in issue.lower() for issue in check_hard_constraints(assignment, []))


def test_common_module_combines_cohorts_and_uses_big_room() -> None:
    """Common modules should be scheduled once using combined enrolment."""
    from generator.scheduler import generate_schedule

    courses = [
        make_course(module_code="UCM1001", prog_yr="DSC/YR 1", class_size=40, is_common_module=True),
        make_course(module_code="UCM1001", prog_yr="MEC/YR 1", class_size=35, is_common_module=True, staff_ids=["S002"]),
    ]
    rooms = [Room("SMALL", 50, "physical"), Room("BIG", 100, "physical")]

    schedule = generate_schedule(courses, rooms, allow_weekly_fallback=False)

    assert len(schedule) == 1
    assert schedule[0].course.class_size == 75
    assert set(schedule[0].course.group_ids) == {"DSC/YR 1", "MEC/YR 1"}
    assert schedule[0].room is not None
    assert schedule[0].room.room_id == "BIG"


def test_common_module_blocks_all_linked_groups() -> None:
    """A merged common module should clash with every cohort taking it."""
    common = make_course(
        module_code="UCM1001",
        prog_yr="DSC/YR 1 / MEC/YR 1",
        class_size=75,
        staff_ids=["S001"],
        is_common_module=True,
        group_ids=["DSC/YR 1", "MEC/YR 1"],
    )
    existing = [Assignment(common, Room("BIG", 100, "physical"), TimeSlot("Monday", "09:00", 1))]
    candidate = Assignment(
        make_course(module_code="MEC1001", prog_yr="MEC/YR 1", staff_ids=["S099"]),
        Room("R2", 100, "physical"),
        TimeSlot("Monday", "10:00", 1),
    )

    assert any("student group clash" in issue.lower() for issue in check_hard_constraints(candidate, existing))


def test_common_module_uses_authoritative_shared_rows_without_duplicates() -> None:
    """Central shared rows should replace matching programme-file duplicates."""
    from data.loader import CommonModuleRule
    from generator.scheduler import prepare_courses_for_scheduling

    rule = CommonModuleRule(
        rule_id="eng1001-y1",
        module_codes=("ENG1001",),
        year=1,
        programmes=(),
        excluded_programmes=("DSC", "EDE", "METS"),
        all_programmes=True,
    )
    central = make_course(
        module_code="ENG1001",
        activity="Lecture",
        prog_yr="EPE, MDME, RSE (L1)",
        source_file="Requirements Template_ENG.xlsx",
        is_common_module=True,
    )
    duplicate = make_course(
        module_code="ENG1001",
        activity="Lecture",
        prog_yr="MDME / Year 1",
        source_file="MDME_Year 1.xlsx",
        is_common_module=True,
    )
    excluded = make_course(
        module_code="ENG1001",
        activity="Lecture",
        prog_yr="DSC / Year 1",
        source_file="2510_DSC.xlsx",
        is_common_module=True,
    )

    prepared = prepare_courses_for_scheduling([central, duplicate, excluded], [rule])

    assert len(prepared) == 2
    central_result = next(course for course in prepared if course.source_file == "Requirements Template_ENG.xlsx")
    assert central_result.group_ids == ["EPE/Y1", "MDME/Y1", "RSE/Y1"]
    assert any(course.prog_yr == "DSC / Year 1" for course in prepared)
    assert not any(course.source_file == "MDME_Year 1.xlsx" for course in prepared)


def test_common_module_same_code_different_years_stays_separate() -> None:
    """Separate year rules for one module must not collapse into one session."""
    from data.loader import CommonModuleRule
    from generator.scheduler import prepare_courses_for_scheduling

    rules = [
        CommonModuleRule("inf1003-y1", ("INF1003",), 1, ("DSC", "ICT"), (), False),
        CommonModuleRule("inf1003-y2", ("INF1003",), 2, ("RSE", "ICT"), (), False),
    ]
    courses = [
        make_course(module_code="INF1003", prog_yr="DSC / Year 1", class_size=40, is_common_module=True),
        make_course(module_code="INF1003", prog_yr="RSE / Year 2", class_size=55, is_common_module=True),
    ]

    prepared = prepare_courses_for_scheduling(courses, rules)

    assert len(prepared) == 2
    assert sorted(course.class_size for course in prepared) == [40, 55]
    assert {tuple(course.group_ids) for course in prepared} == {("DSC/Y1",), ("RSE/Y2",)}


def test_exporter_puts_assigned_room_id_in_room1() -> None:
    """Template 2 Room1 column should contain the assigned room ID."""
    from output.exporter import assignment_to_row

    assignment = Assignment(
        course=make_course(group_ids=["DSC/YR 1"]),
        room=Room("PGB-LT-01", 120, "physical"),
        timeslot=TimeSlot("Monday", "09:00", 1),
    )

    row = assignment_to_row(assignment)

    assert row["Room1"] == "PGB-LT-01"
    assert row["Location Hostkey"] == "PGB-LT-01"
    assert row["Group"] == "DSC/YR 1"


def test_public_holiday_week_causes_hard_violation(monkeypatch) -> None:
    """Public holiday weeks should be blocked by hard constraints."""
    import engine.constraint_checker as checker

    monkeypatch.setattr(checker, "PUBLIC_HOLIDAY_WEEKS", {4})
    monkeypatch.setattr(checker, "BLOCKED_WEEKS", {4})
    assignment = Assignment(
        course=make_course(teaching_weeks=[4]),
        room=Room("R1", 100, "physical"),
        timeslot=TimeSlot("Monday", "09:00", 4),
    )

    violations = check_hard_constraints(assignment, [])

    assert "Class scheduled during public holiday week" in violations


def test_day_specific_public_holiday_blocks_only_the_holiday() -> None:
    """Deepavali should block Monday of week 8 without blocking the whole week."""
    holiday = Assignment(
        course=make_course(teaching_weeks=[8]),
        room=Room("R1", 100, "physical"),
        timeslot=TimeSlot("Monday", "09:00", 8),
    )
    next_day = Assignment(
        course=make_course(teaching_weeks=[8]),
        room=Room("R1", 100, "physical"),
        timeslot=TimeSlot("Tuesday", "09:00", 8),
    )

    assert any("Deepavali" in issue for issue in check_hard_constraints(holiday, []))
    assert not any("public holiday" in issue.lower() for issue in check_hard_constraints(next_day, []))


def test_generated_timeslots_exclude_day_specific_public_holiday() -> None:
    """Candidate generation should skip the closed day while retaining week 8."""
    from generator.scheduler import generate_timeslots

    slots = generate_timeslots([8])

    assert slots
    assert not any(slot.week == 8 and slot.day == "Monday" for slot in slots)
    assert any(slot.week == 8 and slot.day == "Tuesday" for slot in slots)


def test_term_break_week_causes_hard_violation() -> None:
    """Term break weeks should be blocked by hard constraints."""
    assignment = Assignment(
        course=make_course(teaching_weeks=[7]),
        room=Room("R1", 100, "physical"),
        timeslot=TimeSlot("Monday", "09:00", 7),
    )

    violations = check_hard_constraints(assignment, [])

    assert "Class scheduled during term break week" in violations


def test_scheduler_does_not_generate_timeslots_for_blocked_weeks(monkeypatch) -> None:
    """Candidate timeslots should exclude blocked academic weeks."""
    import generator.scheduler as scheduler

    monkeypatch.setattr(scheduler, "BLOCKED_WEEKS", {2})

    timeslots = scheduler.generate_timeslots([1, 2, 3])

    assert {slot.week for slot in timeslots} == {1, 3}


def test_normal_teaching_week_remains_valid() -> None:
    """A normal teaching week should not trigger calendar hard violations."""
    assignment = Assignment(
        course=make_course(teaching_weeks=[1]),
        room=Room("R1", 100, "physical"),
        timeslot=TimeSlot("Monday", "09:00", 1),
    )

    violations = check_hard_constraints(assignment, [])

    assert violations == []


def test_indexed_scheduler_still_prevents_room_clashes(monkeypatch) -> None:
    """The indexed scheduler should avoid assigning two classes to the same room and slot."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00"])

    courses = [
        make_course(module_code="DSC2001", prog_yr="DSC/YR 1", staff_ids=["S001"]),
        make_course(module_code="DSC2002", prog_yr="DSC/YR 2", staff_ids=["S002"]),
    ]
    rooms = [Room("R1", 100, "physical")]

    schedule = scheduler.generate_schedule(courses, rooms, allow_weekly_fallback=False)

    scheduled = [item for item in schedule if item.room is not None and item.timeslot is not None]
    assert len(scheduled) == 1
    assert scheduled[0].room.room_id == "R1"


def test_indexed_scheduler_still_prevents_tutor_clashes(monkeypatch) -> None:
    """The indexed scheduler should avoid tutor double-booking."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00"])

    courses = [
        make_course(module_code="DSC3001", prog_yr="DSC/YR 1", staff_ids=["S001"]),
        make_course(module_code="DSC3002", prog_yr="DSC/YR 2", staff_ids=["S001"]),
    ]
    rooms = [Room("R1", 100, "physical"), Room("R2", 100, "physical")]

    schedule = scheduler.generate_schedule(courses, rooms, allow_weekly_fallback=False)

    scheduled = [item for item in schedule if item.room is not None and item.timeslot is not None]
    assert len(scheduled) == 1


def test_indexed_scheduler_still_prevents_group_clashes(monkeypatch) -> None:
    """The indexed scheduler should avoid student group double-booking."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00"])

    courses = [
        make_course(module_code="DSC4001", prog_yr="DSC/YR 1", staff_ids=["S001"]),
        make_course(module_code="DSC4002", prog_yr="DSC/YR 1", staff_ids=["S002"]),
    ]
    rooms = [Room("R1", 100, "physical"), Room("R2", 100, "physical")]

    schedule = scheduler.generate_schedule(courses, rooms, allow_weekly_fallback=False)

    scheduled = [item for item in schedule if item.room is not None and item.timeslot is not None]
    assert len(scheduled) == 1


def test_indexed_scheduler_prevents_compact_programme_year_group_clash(monkeypatch) -> None:
    """The scheduler must block equivalent compact and canonical group labels."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Tuesday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["13:00"])

    courses = [
        make_course(
            module_code="ENG1008",
            delivery_mode="Online - Synchronous",
            prog_yr="EDE/Y1 / EPE/Y1",
            group_ids=["EDE/Y1", "EPE/Y1"],
            class_size=100,
            staff_ids=["S001"],
        ),
        make_course(
            module_code="EPE1001",
            delivery_mode="f2f",
            prog_yr="EPE/1",
            group_ids=["EPE/1"],
            class_size=30,
            staff_ids=["S002"],
        ),
    ]
    rooms = [Room("ONLINE_ROOM", 9999, "virtual"), Room("R1", 100, "physical")]

    schedule = scheduler.generate_schedule(courses, rooms, allow_weekly_fallback=False)

    scheduled = [item for item in schedule if item.room is not None and item.timeslot is not None]
    assert len(scheduled) == 1


def test_indexed_scheduler_blocks_parent_cohort_and_subgroup_clash(monkeypatch) -> None:
    """The fast scheduler index must enforce parent/subgroup overlap semantics."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Tuesday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["13:00"])

    courses = [
        make_course(module_code="EPE1001", group_ids=["EPE/Y1"], staff_ids=["S001"]),
        make_course(module_code="EPE1002", group_ids=["EPE/Y1/P1"], staff_ids=["S002"]),
    ]
    rooms = [Room("R1", 100, "physical"), Room("R2", 100, "physical")]

    schedule = scheduler.generate_schedule(courses, rooms, allow_weekly_fallback=False)

    scheduled = [item for item in schedule if item.room is not None and item.timeslot is not None]
    assert len(scheduled) == 1


def test_indexed_scheduler_blocks_name_only_tutor_clash(monkeypatch) -> None:
    """The fast index must enforce tutor names when IDs are unavailable."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Tuesday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["13:00"])
    courses = [
        make_course(module_code="DSC3002A", staff_ids=[], staff_names=["Mark Teo"], group_ids=["DSC/Y1"]),
        make_course(module_code="DSC3002B", staff_ids=[], staff_names=["MARK  TEO"], group_ids=["DSC/Y2"]),
    ]
    rooms = [Room("R1", 100, "physical"), Room("R2", 100, "physical")]

    schedule = scheduler.generate_schedule(courses, rooms, allow_weekly_fallback=False)

    scheduled = [item for item in schedule if item.room is not None and item.timeslot is not None]
    assert len(scheduled) == 1


def test_room_ordering_prefers_smaller_sufficient_rooms() -> None:
    """Room ordering should try the tightest sufficient room first."""
    from generator.scheduler import get_candidate_rooms

    course = make_course(class_size=50)
    rooms = [Room("LARGE", 120, "physical"), Room("SMALL", 60, "physical")]

    ordered = get_candidate_rooms(course, rooms)

    assert [room.room_id for room in ordered] == ["SMALL", "LARGE"]


def test_course_ordering_prioritises_more_constrained_courses() -> None:
    """Course difficulty should put larger courses with fewer suitable rooms first."""
    from generator.scheduler import _course_difficulty

    rooms = [Room("SMALL", 40, "physical"), Room("LARGE", 100, "physical")]
    constrained = make_course(module_code="DSC6010", class_size=60)
    flexible = make_course(module_code="DSC6020", class_size=30)

    ordered = sorted([flexible, constrained], key=lambda course: _course_difficulty(course, rooms))

    assert ordered[0].module_code == "DSC6010"


def test_constrained_course_ordering_is_deterministic() -> None:
    """Repeated constrained-first sorting should produce the same order."""
    from generator.scheduler import _course_difficulty

    rooms = [Room("SMALL", 40, "physical"), Room("LARGE", 100, "physical")]
    courses = [
        make_course(module_code="DSC6030", class_size=30, duration_hrs=1),
        make_course(module_code="DSC6010", class_size=60, duration_hrs=2),
        make_course(module_code="DSC6020", class_size=45, duration_hrs=3),
    ]

    first = [course.module_code for course in sorted(courses, key=lambda course: _course_difficulty(course, rooms))]
    second = [course.module_code for course in sorted(courses, key=lambda course: _course_difficulty(course, rooms))]

    assert first == second


def test_engineering_candidate_generation_excludes_blocked_weeks(monkeypatch) -> None:
    """Engineering candidate generation should skip blocked weeks before search."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "BLOCKED_WEEKS", {7})

    timeslots = scheduler.generate_timeslots([6, 7, 8])

    assert {slot.week for slot in timeslots} == {6, 8}


def test_dsc_input_scheduled_rows_still_have_zero_hard_violations() -> None:
    """Scheduled DSC rows should remain hard-feasible after scheduler changes."""
    from config import DEFAULT_COMMON_MODULE_FILE, DEFAULT_COURSE_FILE, DEFAULT_ROOM_FILE
    from data.loader import load_common_modules, load_courses_from_requirements, load_rooms_from_csv
    from engine.constraint_checker import count_hard_violations
    from generator.scheduler import generate_schedule

    common_modules = load_common_modules(DEFAULT_COMMON_MODULE_FILE)
    courses, _ = load_courses_from_requirements(DEFAULT_COURSE_FILE, common_modules=common_modules)
    rooms = load_rooms_from_csv(DEFAULT_ROOM_FILE)

    schedule = generate_schedule(courses, rooms)

    scheduled = [item for item in schedule if item.room is not None and item.timeslot is not None]
    unscheduled_reasons = [
        reason
        for item in schedule
        if item.room is None or item.timeslot is None
        for reason in item.hard_violations
    ]

    assert count_hard_violations(scheduled) == 0
    assert any("Remark requires" in reason or "Could not find feasible" in reason for reason in unscheduled_reasons)



def test_retry_pass_can_schedule_failed_assignment(monkeypatch) -> None:
    """The retry pass should recover a course that the first pass left unscheduled."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00"])

    existing = [
        Assignment(
            course=make_course(module_code="DSC5001", prog_yr="DSC/YR 1", staff_ids=["S001"]),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        )
    ]
    failed = Assignment(
        course=make_course(module_code="DSC5002", prog_yr="DSC/YR 2", staff_ids=["S002"]),
        room=None,
        timeslot=None,
        hard_violations=["Could not find feasible weekly room/day/start pattern"],
    )

    result = scheduler.retry_unscheduled_assignments(existing + [failed], [Room("R1", 100, "physical"), Room("R2", 100, "physical")], scheduler.build_schedule_index(existing))
    scheduled = [item for item in result if item.room is not None and item.timeslot is not None]

    assert len(scheduled) == 2
    assert count_hard_violations(result) == 0


def test_retry_pass_targets_failed_week_only(monkeypatch) -> None:
    """The retry pass should not reschedule weeks that already have placements."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00", "10:00"])

    course = make_course(
        module_code="DSC5050",
        activity="Quiz",
        prog_yr="DSC/YR 2",
        staff_ids=["S002"],
        duration_hrs=1,
        teaching_weeks=[1, 2],
    )
    existing = [
        Assignment(
            course=course,
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        )
    ]
    failed = Assignment(
        course=course,
        room=None,
        timeslot=None,
        hard_violations=["Could not find feasible slot for week 2"],
    )

    result = scheduler.retry_unscheduled_assignments(existing + [failed], [Room("R1", 100, "physical")], scheduler.build_schedule_index(existing))
    scheduled_weeks = sorted(item.timeslot.week for item in result if item.timeslot is not None)

    assert scheduled_weeks == [1, 2]
    assert count_hard_violations(result) == 0


def test_retry_pass_does_not_create_room_clashes(monkeypatch) -> None:
    """The retry pass should keep room occupancy clash-free."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00", "10:00"])

    existing = [
        Assignment(
            course=make_course(module_code="DSC5101", activity="Quiz", prog_yr="DSC/YR 1", staff_ids=["S001"], duration_hrs=1),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        )
    ]
    failed = Assignment(
        course=make_course(module_code="DSC5102", activity="Quiz", prog_yr="DSC/YR 2", staff_ids=["S002"], duration_hrs=1),
        room=None,
        timeslot=None,
        hard_violations=["Could not find feasible weekly room/day/start pattern"],
    )

    result = scheduler.retry_unscheduled_assignments(existing + [failed], [Room("R1", 100, "physical"), Room("R2", 100, "physical")], scheduler.build_schedule_index(existing))
    scheduled = [item for item in result if item.room is not None and item.timeslot is not None]

    occupied = {(item.timeslot.week, item.timeslot.day, item.timeslot.start_time, item.room.room_id) for item in scheduled}
    assert len(occupied) == len(scheduled)
    assert count_hard_violations(result) == 0


def test_retry_pass_does_not_create_tutor_clashes(monkeypatch) -> None:
    """The retry pass should keep tutor occupancy clash-free."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00", "10:00"])

    existing = [
        Assignment(
            course=make_course(module_code="DSC5201", activity="Quiz", prog_yr="DSC/YR 1", staff_ids=["S001"], duration_hrs=1),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        )
    ]
    failed = Assignment(
        course=make_course(module_code="DSC5202", activity="Quiz", prog_yr="DSC/YR 2", staff_ids=["S001"], duration_hrs=1),
        room=None,
        timeslot=None,
        hard_violations=["Could not find feasible weekly room/day/start pattern"],
    )

    result = scheduler.retry_unscheduled_assignments(existing + [failed], [Room("R1", 100, "physical"), Room("R2", 100, "physical")], scheduler.build_schedule_index(existing))
    scheduled = [item for item in result if item.room is not None and item.timeslot is not None]

    assert len(scheduled) == 2
    assert count_hard_violations(result) == 0


def test_retry_pass_does_not_create_group_clashes(monkeypatch) -> None:
    """The retry pass should keep student-group occupancy clash-free."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00", "10:00"])

    existing = [
        Assignment(
            course=make_course(module_code="DSC5301", activity="Quiz", prog_yr="DSC/YR 1", staff_ids=["S001"], duration_hrs=1),
            room=Room("R1", 100, "physical"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        )
    ]
    failed = Assignment(
        course=make_course(module_code="DSC5302", activity="Quiz", prog_yr="DSC/YR 1", staff_ids=["S002"], duration_hrs=1),
        room=None,
        timeslot=None,
        hard_violations=["Could not find feasible weekly room/day/start pattern"],
    )

    result = scheduler.retry_unscheduled_assignments(existing + [failed], [Room("R1", 100, "physical"), Room("R2", 100, "physical")], scheduler.build_schedule_index(existing))
    scheduled = [item for item in result if item.room is not None and item.timeslot is not None]

    assert len(scheduled) == 2
    assert count_hard_violations(result) == 0


def test_retry_pass_keeps_unscheduled_assignments_reported_separately(monkeypatch) -> None:
    """Impossible courses should remain unscheduled after the retry pass."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00"])

    existing = [
        Assignment(
            course=make_course(module_code="DSC5401", prog_yr="DSC/YR 1", staff_ids=["S001"]),
            room=Room("R1", 10, "physical"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        )
    ]
    failed = Assignment(
        course=make_course(module_code="DSC5402", activity="Quiz", prog_yr="DSC/YR 2", class_size=50, staff_ids=["S002"], duration_hrs=1),
        room=None,
        timeslot=None,
        hard_violations=["Could not find feasible weekly room/day/start pattern"],
    )

    result = scheduler.retry_unscheduled_assignments(existing + [failed], [Room("R1", 10, "physical")], scheduler.build_schedule_index(existing))
    scheduled = [item for item in result if item.room is not None and item.timeslot is not None]
    unscheduled = [item for item in result if item.room is None or item.timeslot is None]

    assert len(scheduled) == 1
    assert len(unscheduled) == 1
    assert unscheduled[0].room is None
    assert unscheduled[0].timeslot is None
    assert unscheduled[0].hard_violations


def test_max_candidate_patterns_can_leave_course_unscheduled() -> None:
    """A demo candidate-pattern cap should stop search and leave the course unscheduled."""
    from generator import scheduler

    course = make_course(module_code="DSC5501")
    rooms = [Room("R1", 100, "physical")]

    schedule = scheduler.generate_schedule([course], rooms, max_candidate_patterns=0)

    assert len(schedule) == 1
    assert schedule[0].room is None
    assert schedule[0].timeslot is None
    assert scheduler.MAX_CANDIDATE_PATTERN_LIMIT_REASON in schedule[0].hard_violations


def test_candidate_limit_uses_weekly_fallback_when_safe(monkeypatch) -> None:
    """A capped full-pattern search should still try the existing weekly fallback."""
    from generator import scheduler

    course = make_course(module_code="DSC5502", teaching_weeks=[1], duration_hrs=1)
    room = Room("R1", 100, "physical")
    fallback_assignment = Assignment(course, room, TimeSlot("Monday", "09:00", 1))

    monkeypatch.setattr(
        scheduler,
        "schedule_course",
        lambda *args, **kwargs: [Assignment(course, None, None, hard_violations=[scheduler.MAX_CANDIDATE_PATTERN_LIMIT_REASON])],
    )
    monkeypatch.setattr(scheduler, "schedule_course_for_weeks", lambda *args, **kwargs: [fallback_assignment])

    schedule = scheduler.generate_schedule([course], [room], max_candidate_patterns=1)

    assert schedule == [fallback_assignment]
    assert sum(len(check_hard_constraints(item, [])) for item in schedule) == 0


def test_candidate_limit_counts_fast_precheck_rejections(monkeypatch) -> None:
    """Every compatible room/day/start pattern examined should consume the demo budget."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00"])

    first = make_course(module_code="DSC5503", prog_yr="DSC/YR 1", staff_ids=["S001"])
    second = make_course(module_code="DSC5504", prog_yr="DSC/YR 2", staff_ids=["S002"])
    rooms = [Room("R1", 100, "physical"), Room("R2", 100, "physical")]

    schedule = scheduler.generate_schedule([first, second], rooms, max_candidate_patterns=1)

    scheduled = [item for item in schedule if item.room is not None and item.timeslot is not None]
    assert len(scheduled) == 1
    assert scheduled[0].room.room_id == "R1"
    unscheduled = [item for item in schedule if item.room is None or item.timeslot is None]
    assert len(unscheduled) == 1
    assert scheduler.MAX_CANDIDATE_PATTERN_LIMIT_REASON in unscheduled[0].hard_violations
    assert count_hard_violations(scheduled) == 0


def test_retry_budget_skips_candidate_limit_placeholders(monkeypatch) -> None:
    """Candidate-limit placeholders should not consume capped retry slots."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00"])

    candidate_limited = Assignment(
        course=make_course(module_code="DSC5601", class_size=1, duration_hrs=1),
        room=None,
        timeslot=None,
        hard_violations=[scheduler.MAX_CANDIDATE_PATTERN_LIMIT_REASON],
    )
    retriable = Assignment(
        course=make_course(module_code="DSC5602", class_size=50, duration_hrs=1),
        room=None,
        timeslot=None,
        hard_violations=["Could not find feasible slot for week 1"],
    )

    result = scheduler.retry_unscheduled_assignments(
        [candidate_limited, retriable],
        [Room("R1", 100, "physical")],
        scheduler.build_schedule_index([]),
        max_retry_assignments=1,
    )

    scheduled = [item for item in result if item.room is not None and item.timeslot is not None]
    still_unscheduled = [item for item in result if item.room is None or item.timeslot is None]
    assert [item.course.module_code for item in scheduled] == ["DSC5602"]
    assert len(still_unscheduled) == 1
    assert scheduler.MAX_CANDIDATE_PATTERN_LIMIT_REASON in still_unscheduled[0].hard_violations
    assert sum(len(check_hard_constraints(item, [])) for item in scheduled) == 0


def test_candidate_limit_excludes_incompatible_rooms() -> None:
    """Physical rooms should not consume candidate budget for online courses."""
    from generator import scheduler

    course = make_course(module_code="DSC5601", delivery_mode="Online - Synchronous")
    rooms = [Room("PHYSICAL", 100, "physical"), Room("ONLINE", 100, "virtual")]

    schedule = scheduler.generate_schedule([course], rooms, max_candidate_patterns=1)

    assert len(schedule) == 1
    assert schedule[0].room is not None
    assert schedule[0].room.room_id == "ONLINE"
    assert count_hard_violations(schedule) == 0


def test_scheduler_places_unrelated_online_courses_concurrently(monkeypatch) -> None:
    """The scheduler should not reserve ONLINE_ROOM as an exclusive venue."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00"])

    courses = [
        make_course(module_code="DSC5701", delivery_mode="Online - Synchronous", staff_ids=["S001"], prog_yr="DSC/YR 1"),
        make_course(module_code="DSC5702", delivery_mode="Online - Synchronous", staff_ids=["S002"], prog_yr="DSC/YR 2"),
    ]
    rooms = [Room("ONLINE_ROOM", 9999, "virtual")]

    schedule = scheduler.generate_schedule(courses, rooms, allow_weekly_fallback=False)

    scheduled = [item for item in schedule if item.room is not None and item.timeslot is not None]
    assert len(scheduled) == 2
    assert {item.room.room_id for item in scheduled} == {"ONLINE_ROOM"}
    assert count_hard_violations(schedule) == 0


def test_short_campus_day_soft_constraint_is_reported() -> None:
    """One short F2F campus day should be visible as a soft issue."""
    assignment = Assignment(
        course=make_course(duration_hrs=2, group_ids=["DSC/YR 1"]),
        room=Room("R1", 100, "physical"),
        timeslot=TimeSlot("Monday", "10:00", 1),
    )

    annotate_schedule_violations([assignment])

    assert any(issue.startswith(SOFT_RULE_SHORT_CAMPUS_DAY) for issue in assignment.soft_violations)
    assert soft_violation_breakdown([assignment])[SOFT_RULE_SHORT_CAMPUS_DAY] == 1


def test_short_campus_day_does_not_penalise_online_only_day() -> None:
    """Fully online days should not trigger the campus-day soft rule."""
    assignment = Assignment(
        course=make_course(delivery_mode="Online - Synchronous", duration_hrs=2, group_ids=["DSC/YR 1"]),
        room=Room("ONLINE_ROOM", 9999, "virtual"),
        timeslot=TimeSlot("Wednesday", "10:00", 1),
    )

    annotate_schedule_violations([assignment])

    assert not any(issue.startswith(SOFT_RULE_SHORT_CAMPUS_DAY) for issue in assignment.soft_violations)


def test_programme_online_day_clustering_soft_constraint_is_reported() -> None:
    """Online classes for a programme/year should prefer one Monday/Tuesday day."""
    assignments = [
        Assignment(
            course=make_course(module_code="DSC1001", delivery_mode="Online - Synchronous", group_ids=["DSC/YR 1"]),
            room=Room("ONLINE_ROOM", 9999, "virtual"),
            timeslot=TimeSlot("Monday", "09:00", 1),
        ),
        Assignment(
            course=make_course(module_code="DSC1002", delivery_mode="Online - Synchronous", group_ids=["DSC/YR 1"]),
            room=Room("ONLINE_ROOM", 9999, "virtual"),
            timeslot=TimeSlot("Thursday", "09:00", 1),
        ),
    ]

    annotate_schedule_violations(assignments)

    second_issues = assignments[1].soft_violations
    assert any(issue.startswith(SOFT_RULE_PROGRAMME_ONLINE_DAY_SPREAD) for issue in second_issues)
    assert any(issue.startswith(SOFT_RULE_ONLINE_PREFERRED_DAY) for issue in second_issues)

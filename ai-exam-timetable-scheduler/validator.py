"""Independent timetable checker.

It does not trust the solver: it inspects the final schedule itself and reports every
pair of exams placed in the same slot that share at least one student.
"""

from itertools import combinations


def validate_schedule(exams, schedule):
    """exams: {exam: [student ids]}, schedule: {exam: slot}. Returns a validation report."""
    placed = [exam for exam in exams if exam in schedule]
    conflicts = []
    for first, second in combinations(placed, 2):
        if schedule[first] != schedule[second]:
            continue
        shared = [student for student in exams[first] if student in exams[second]]
        if shared:
            conflicts.append({"exams": [first, second], "slot": schedule[first], "shared_students": shared})

    unscheduled = [exam for exam in exams if exam not in schedule]
    return {
        "valid": not conflicts and not unscheduled,
        "student_clashes": sum(len(conflict["shared_students"]) for conflict in conflicts),
        "conflicts": conflicts,
        "unscheduled": unscheduled,
    }

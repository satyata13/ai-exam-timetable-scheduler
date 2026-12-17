"""Automated tests for the solver, the validator and the Flask API.

Run from the project folder:  python -m unittest discover tests -v
"""

import random
import unittest
from itertools import product

from app import app
from solver import ExamTimetableCSP, solve
from validator import validate_schedule

SAMPLE_EXAMS = {
    "CS101": ["S1", "S2", "S3"],
    "MA101": ["S2", "S4"],
    "PH101": ["S1", "S4", "S5"],
    "EE101": ["S3", "S5"],
}
SAMPLE_SLOTS = ["Day 1 — 9:00 AM", "Day 1 — 1:00 PM", "Day 2 — 9:00 AM", "Day 2 — 1:00 PM"]
TWO_SLOTS = SAMPLE_SLOTS[:2]


def payload(exams, slots, **extra):
    """Build a request body in the same shape the browser sends."""
    return {"exams": [{"name": name, "students": students} for name, students in exams.items()], "slots": slots, **extra}


class SolverTests(unittest.TestCase):
    def test_sample_data_gives_valid_timetable(self):
        result = solve(SAMPLE_EXAMS, SAMPLE_SLOTS)
        self.assertEqual(result["status"], "solved")
        self.assertEqual(set(result["schedule"]), set(SAMPLE_EXAMS))
        self.assertTrue(validate_schedule(SAMPLE_EXAMS, result["schedule"])["valid"])

    def test_exams_sharing_a_student_get_different_slots(self):
        schedule = solve({"A": ["S1", "S2"], "B": ["S2", "S3"]}, TWO_SLOTS)["schedule"]
        self.assertNotEqual(schedule["A"], schedule["B"])

    def test_three_exams_one_student_two_slots_is_impossible(self):
        result = solve({"A": ["S1"], "B": ["S1"], "C": ["S1"]}, TWO_SLOTS)
        self.assertEqual(result["status"], "no_solution")
        self.assertIsNone(result["schedule"])
        self.assertGreater(result["stats"]["backtracks"], 0)

    def test_forward_checking_removes_slot_from_neighbours_only(self):
        csp = ExamTimetableCSP({"A": ["S1"], "B": ["S1"], "C": ["S2"]}, SAMPLE_SLOTS)
        removed, ok = csp.forward_check("A", SAMPLE_SLOTS[0], {"A": SAMPLE_SLOTS[0]})
        self.assertTrue(ok)
        self.assertEqual(removed, [("B", 0)])
        self.assertEqual(csp.domains["B"], SAMPLE_SLOTS[1:])
        self.assertEqual(csp.domains["C"], SAMPLE_SLOTS)  # C shares no student with A
        self.assertEqual(csp.pruned, 1)

    def test_forward_checking_detects_empty_domain(self):
        csp = ExamTimetableCSP({"A": ["S1"], "B": ["S1"]}, ["Only slot"])
        _, ok = csp.forward_check("A", "Only slot", {"A": "Only slot"})
        self.assertFalse(ok)
        self.assertEqual(csp.domains["B"], [])

    def test_restore_puts_values_back_in_original_order(self):
        csp = ExamTimetableCSP({"A": ["S1"], "B": ["S1"], "C": ["S1"]}, SAMPLE_SLOTS)
        removed, _ = csp.forward_check("A", SAMPLE_SLOTS[2], {"A": SAMPLE_SLOTS[2]})
        self.assertEqual(len(removed), 2)
        csp.restore(SAMPLE_SLOTS[2], removed)
        self.assertEqual(csp.domains, {exam: SAMPLE_SLOTS for exam in "ABC"})

    def test_domains_fully_restored_after_failed_search(self):
        csp = ExamTimetableCSP(SAMPLE_EXAMS, TWO_SLOTS)
        self.assertEqual(csp.solve()["status"], "no_solution")
        self.assertEqual(csp.domains, {exam: TWO_SLOTS for exam in SAMPLE_EXAMS})

    def test_backtracking_demo_statistics(self):
        exams = {"CS101": ["S1"], "MA101": ["S2"], "PH101": ["S1", "S3"], "EE101": ["S2", "S3"]}
        result = solve(exams, TWO_SLOTS)
        self.assertEqual(result["status"], "solved")
        self.assertEqual(result["stats"], {"assignment_attempts": 6, "backtracks": 2, "values_pruned": 4})
        self.assertTrue(validate_schedule(exams, result["schedule"])["valid"])

    def test_search_limit_stops_the_solver(self):
        result = solve({"A": ["S1"], "B": ["S1"], "C": ["S1"]}, TWO_SLOTS, max_attempts=2)
        self.assertEqual(result["status"], "limit_reached")
        self.assertEqual(result["stats"]["assignment_attempts"], 2)

    def test_agrees_with_brute_force_on_random_problems(self):
        """Try every possible schedule by brute force and check the solver reaches the same answer."""
        rng = random.Random(7)
        students = [f"S{i}" for i in range(1, 9)]
        solved_after_backtracking = 0
        for _ in range(2000):
            exams = {f"E{i}": rng.sample(students, rng.randint(1, 2)) for i in range(rng.randint(2, 8))}
            slots = [f"T{i}" for i in range(rng.randint(2, 3))]
            solvable = any(validate_schedule(exams, dict(zip(exams, combo)))["valid"]
                           for combo in product(slots, repeat=len(exams)))
            result = solve(exams, slots)
            self.assertEqual(result["status"] == "solved", solvable, (exams, slots))
            if solvable:
                self.assertTrue(validate_schedule(exams, result["schedule"])["valid"])
                solved_after_backtracking += result["stats"]["backtracks"] > 0
        self.assertGreater(solved_after_backtracking, 0)  # the backtrack-then-succeed path was exercised


class ValidatorTests(unittest.TestCase):
    def test_detects_manually_introduced_conflict(self):
        schedule = {"CS101": "D1", "MA101": "D1", "PH101": "D2", "EE101": "D3"}
        report = validate_schedule(SAMPLE_EXAMS, schedule)
        self.assertFalse(report["valid"])
        self.assertEqual(report["conflicts"], [{"exams": ["CS101", "MA101"], "slot": "D1", "shared_students": ["S2"]}])
        self.assertEqual(report["student_clashes"], 1)

    def test_counts_every_shared_student(self):
        report = validate_schedule({"A": ["S1", "S2"], "B": ["S2", "S1"]}, {"A": "X", "B": "X"})
        self.assertEqual(report["student_clashes"], 2)

    def test_reports_unscheduled_exams(self):
        report = validate_schedule(SAMPLE_EXAMS, {"CS101": "D1"})
        self.assertFalse(report["valid"])
        self.assertEqual(report["unscheduled"], ["MA101", "PH101", "EE101"])


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def assert_error(self, url, body, expected):
        response = self.client.post(url, json=body)
        self.assertEqual(response.status_code, 400)
        self.assertIn(expected, response.get_json()["error"])

    def test_page_and_health(self):
        self.assertIn(b"Generate Timetable Using AI", self.client.get("/").data)
        self.assertEqual(self.client.get("/api/health").get_json(), {"status": "ok"})

    def test_generate_sample(self):
        response = self.client.post("/api/generate", json=payload(SAMPLE_EXAMS, SAMPLE_SLOTS))
        data = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data["status"], "solved")
        self.assertTrue(data["validation"]["valid"])
        self.assertEqual(set(data["schedule"]), set(SAMPLE_EXAMS))
        self.assertEqual(data["stats"], {"assignment_attempts": 4, "backtracks": 0, "values_pruned": 5})

    def test_generate_reports_no_solution(self):
        data = self.client.post("/api/generate", json=payload({"A": ["S1"], "B": ["S1"], "C": ["S1"]}, TWO_SLOTS)).get_json()
        self.assertEqual(data["status"], "no_solution")
        self.assertIsNone(data["schedule"])
        self.assertIsNone(data["validation"])
        self.assertIn("Student S1 is enrolled in 3 exams but only 2 slots exist", data["message"])

    def test_missing_or_empty_input_rejected(self):
        cases = [
            ({"slots": SAMPLE_SLOTS}, "No exams provided"),
            (payload(SAMPLE_EXAMS, []), "No time slots provided"),
            (payload({"A": []}, SAMPLE_SLOTS), "needs at least one enrolled student"),
            (payload({"   ": ["S1"]}, SAMPLE_SLOTS), "Exam name must be non-empty"),
            (payload({"A": ["S1", ""]}, SAMPLE_SLOTS), "Student ID in A must be non-empty"),
            (payload({"A": "S1, S2"}, SAMPLE_SLOTS), "needs at least one enrolled student"),
        ]
        for body, expected in cases:
            with self.subTest(expected=expected):
                self.assert_error("/api/generate", body, expected)

    def test_duplicate_exams_and_slots_rejected(self):
        duplicate_exam = {"exams": [{"name": "CS101", "students": ["S1"]}, {"name": "cs101", "students": ["S2"]}],
                          "slots": SAMPLE_SLOTS}
        self.assert_error("/api/generate", duplicate_exam, "Duplicate exam name: cs101")
        self.assert_error("/api/generate", payload(SAMPLE_EXAMS, ["Day 1 — 9:00 AM", "day 1 —  9:00 am"]),
                          "Duplicate time slot")

    def test_body_must_be_json_object(self):
        response = self.client.post("/api/generate", data="hello", content_type="text/plain")
        self.assertEqual(response.status_code, 400)
        self.assertIn("JSON object", response.get_json()["error"])

    def test_student_ids_are_case_insensitive(self):
        body = payload({"A": ["s1"], "B": [" S1 "]}, TWO_SLOTS)
        schedule = self.client.post("/api/generate", json=body).get_json()["schedule"]
        self.assertNotEqual(schedule["A"], schedule["B"])

    def test_validate_detects_manual_conflict(self):
        schedule = {"CS101": SAMPLE_SLOTS[0], "MA101": SAMPLE_SLOTS[0], "PH101": SAMPLE_SLOTS[1], "EE101": SAMPLE_SLOTS[2]}
        report = self.client.post("/api/validate", json=payload(SAMPLE_EXAMS, SAMPLE_SLOTS, schedule=schedule)).get_json()
        self.assertFalse(report["validation"]["valid"])
        self.assertEqual(report["validation"]["conflicts"][0]["shared_students"], ["S2"])

    def test_validate_rejects_unknown_exam_or_slot(self):
        self.assert_error("/api/validate", payload(SAMPLE_EXAMS, SAMPLE_SLOTS, schedule={"CS101": "Day 9 — 8:00 PM"}),
                          "unknown time slot")
        self.assert_error("/api/validate", payload(SAMPLE_EXAMS, SAMPLE_SLOTS, schedule={"XX999": SAMPLE_SLOTS[0]}),
                          "unknown exam")
        self.assert_error("/api/validate", payload(SAMPLE_EXAMS, SAMPLE_SLOTS), "Schedule must be an object")


if __name__ == "__main__":
    unittest.main()

"""Flask backend: serves the dashboard and exposes the CSP solver through a JSON API."""

from collections import Counter

from flask import Flask, jsonify, render_template, request

from solver import MAX_ATTEMPTS, solve
from validator import validate_schedule

app = Flask(__name__)


class InputError(ValueError):
    """Invalid request data. The message is sent back to the browser and shown to the user."""


@app.errorhandler(InputError)
def input_error(error):
    return jsonify({"error": str(error)}), 400


def plural(count, word):
    return f"{count} {word}{'' if count == 1 else 's'}"


def clean_text(value, label):
    """Trim the text and collapse repeated spaces; reject anything that is not non-empty text."""
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{label} must be non-empty text.")
    return " ".join(value.split())


def read_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise InputError("Request body must be a JSON object.")
    return data


def parse_exams(raw):
    """Turn [{"name": ..., "students": [...]}, ...] into {exam: [student ids]}, keeping input order."""
    if not isinstance(raw, list) or not raw:
        raise InputError("No exams provided. Add at least one exam.")
    exams = {}
    for item in raw:
        if not isinstance(item, dict):
            raise InputError("Each exam must be an object with 'name' and 'students'.")
        name = clean_text(item.get("name"), "Exam name")
        if name.lower() in {existing.lower() for existing in exams}:
            raise InputError(f"Duplicate exam name: {name}.")
        students = item.get("students")
        if not isinstance(students, list) or not students:
            raise InputError(f"Exam {name} needs at least one enrolled student.")
        # Student IDs are case-insensitive ("s1" is "S1"); repeated IDs are kept once.
        exams[name] = list(dict.fromkeys(clean_text(s, f"Student ID in {name}").upper() for s in students))
    return exams


def parse_slots(raw):
    if not isinstance(raw, list) or not raw:
        raise InputError("No time slots provided. Add at least one time slot.")
    slots = []
    for item in raw:
        slot = clean_text(item, "Time slot")
        if slot.lower() in {existing.lower() for existing in slots}:
            raise InputError(f"Duplicate time slot: {slot}.")
        slots.append(slot)
    return slots


def parse_schedule(raw, exams, slots):
    """Check that a submitted {exam: slot} mapping only uses known exams and slots."""
    if not isinstance(raw, dict):
        raise InputError("Schedule must be an object that maps exam names to time slots.")
    schedule = {}
    for exam, slot in raw.items():
        exam, slot = clean_text(exam, "Exam name"), clean_text(slot, f"Time slot of {exam}")
        if exam not in exams:
            raise InputError(f"Schedule mentions an unknown exam: {exam}.")
        if slot not in slots:
            raise InputError(f"Exam {exam} uses an unknown time slot: {slot}.")
        schedule[exam] = slot
    return schedule


def no_solution_message(exams, slots):
    """Explain a failed search, naming the busiest student when they alone make it impossible."""
    message = f"No valid timetable exists with {plural(len(slots), 'time slot')}."
    student, count = Counter(s for students in exams.values() for s in students).most_common(1)[0]
    if count > len(slots):
        message += f" Student {student} is enrolled in {count} exams but only {plural(len(slots), 'slot')} exist."
    return message + " Add more time slots or change the enrolments."


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})


@app.post("/api/generate")
def generate():
    data = read_body()
    exams = parse_exams(data.get("exams"))
    slots = parse_slots(data.get("slots"))
    result = solve(exams, slots)
    result["validation"] = None

    if result["status"] == "solved":
        # Never trust the solver blindly: check the schedule it produced.
        result["validation"] = validate_schedule(exams, result["schedule"])
        used = len(set(result["schedule"].values()))
        result["message"] = f"Timetable generated: {plural(len(exams), 'exam')} placed using {used} of {plural(len(slots), 'time slot')}."
    elif result["status"] == "no_solution":
        result["message"] = no_solution_message(exams, slots)
    else:
        result["message"] = (f"Search stopped after {MAX_ATTEMPTS:,} attempts without finding a timetable. "
                             "Add more time slots or reduce shared students.")
    return jsonify(result)


@app.post("/api/validate")
def validate():
    data = read_body()
    exams = parse_exams(data.get("exams"))
    slots = parse_slots(data.get("slots"))
    schedule = parse_schedule(data.get("schedule"), exams, slots)
    return jsonify({"validation": validate_schedule(exams, schedule)})


if __name__ == "__main__":
    # Debug mode is for local demonstration only; it listens on 127.0.0.1 (this computer only).
    app.run(debug=True)

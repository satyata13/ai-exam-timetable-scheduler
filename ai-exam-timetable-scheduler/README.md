# AI Exam Timetable Scheduler

**Using Constraint Satisfaction Problem (CSP), Backtracking Search and Forward Checking**

A web application that automatically generates a university examination timetable in which **no student has two
exams at the same time**. You enter exams (with their enrolled students) and the available time slots; a Python
CSP solver running behind a Flask API assigns a slot to every exam. A separate validator then re-checks the result.

| Layer | Technology | Job |
|---|---|---|
| Frontend | HTML5, CSS3, JavaScript | Forms, tables, dashboard, API calls, CSV export |
| Backend | Python, Flask | JSON API, input validation, connects the page to the solver |
| AI | CSP + Backtracking + Forward Checking | Finds a clash-free timetable |
| Data | JSON (in memory) | No database needed |

---

## 1. Setup and run

You need **Python 3.9 or newer**.

```bash
cd ai-exam-timetable-scheduler
python -m venv .venv
```

Activate the virtual environment:

| System | Command |
|---|---|
| Windows (Command Prompt) | `.venv\Scripts\activate` |
| Windows (PowerShell) | `.venv\Scripts\Activate.ps1` |
| macOS / Linux | `source .venv/bin/activate` |

Install dependencies and start the server:

```bash
pip install -r requirements.txt
python app.py
```

Open the address Flask prints, normally **http://127.0.0.1:5000**.

> **macOS note:** if port 5000 is busy (the AirPlay Receiver uses it), run `flask --app app run --port 5050`
> and open http://127.0.0.1:5050 instead.
>
> `app.py` runs Flask in **debug mode on 127.0.0.1 only**, which is suitable for a local demonstration.
> Never run debug mode on a public server.

Run the automated tests (from the project folder, with the virtual environment active):

```bash
python -m unittest discover tests -v
```

---

## 2. Using the application

1. The page opens with **sample data** (4 exams, 4 slots). The dashboard shows the exam count, slot count and status.
2. **Add Exams:** type an exam code (e.g. `CS101`) and its students separated by commas (e.g. `S1, S2, S3`).
   Empty fields and duplicate exam names (case-insensitive) are rejected. Student IDs are converted to upper case,
   so `s1` and `S1` are the same student.
3. **Manage Time Slots:** enter a day (e.g. `Day 1`) and a start time. Duplicate slots are rejected.
4. Click **Generate Timetable Using AI**. A loading indicator appears while the backend runs the solver.
5. **Generated Timetable** shows exams grouped by time slot. **Export CSV** downloads exactly what is shown.
6. **Constraint Violations** shows a green message for a valid timetable or a red warning listing every clash.
7. **AI Algorithm Statistics** shows the real numbers counted during the search.
8. Use the **Move exam** drop-down to move an exam by hand. The backend validator re-checks the timetable, so you
   can watch it detect a clash you introduced on purpose.
9. Changing any exam or slot **clears the old timetable**, because it no longer matches the inputs.
10. The **sample selector** loads three ready-made data sets: the standard sample, a backtracking demo and an
    impossible case. **Clear all** empties everything (useful for showing input-error handling).

---

## 3. How the frontend, Flask backend and AI solver work together

```
 Browser (index.html + script.js)               Flask (app.py)                     Python AI
 ─────────────────────────────────               ──────────────                     ─────────
 exams + slots kept in a JS object
 click "Generate"  ── POST /api/generate ──▶  parse_exams / parse_slots
                     JSON {exams, slots}       (reject bad input → HTTP 400)
                                               solve(exams, slots)  ───────────▶  solver.py
                                                                                   backtracking +
                                                                                   forward checking
                                               validate_schedule(...) ─────────▶  validator.py
                   ◀── JSON {status, schedule,
                        stats, validation, message}
 render timetable, violations, stats

 move an exam      ── POST /api/validate ──▶  parse_schedule → validate_schedule
                   ◀── JSON {validation}
 re-render violations
```

* The browser never decides whether a timetable is valid: the backend does.
* The backend validates every request again (it never trusts the JavaScript checks).
* The backend is **stateless**: every request carries the full data, so no database is required.

---

## 4. The AI algorithm

### CSP formulation

| CSP part | In this project |
|---|---|
| Variables | The exams (CS101, MA101, …) |
| Domain of each variable | The available time slots |
| Constraint | If two exams share at least one student, they must be in different slots |

Two exams that share a student are called **neighbours**. `build_neighbours()` finds every neighbour pair once,
before the search starts.

### Backtracking with forward checking (pseudocode)

```
backtrack(assignment):
    exam = first exam (in input order) with no slot
    if there is none: return assignment                # solution found
    for slot in domain[exam]:
        assignment[exam] = slot                         # attempt
        removed, ok = forward_check(exam, slot)
        if ok and backtrack(assignment) succeeds:
            return the solution
        restore(slot, removed)                          # undo forward checking
        remove exam from assignment                     # backtrack
    return failure

forward_check(exam, slot):
    for each unassigned neighbour of exam:
        remove slot from domain[neighbour]  (remember where it was)
        if domain[neighbour] is empty: return failure   # dead end found early
    return success
```

* **Variable order:** always the first unassigned exam in input order (no MRV or degree heuristic, as required).
* **Why forward checking is enough for consistency:** every time an exam gets a slot, that slot is removed from all
  its unassigned neighbours. So any slot still left in a domain never clashes with an assigned exam.
* **Domain restoration:** `forward_check` records `(neighbour, position)` for every value it removes, and `restore`
  inserts the slot back at the same position. Undo happens in reverse order of the search, so the domains return
  to exactly the state they were in before the assignment.
* **Safety limit:** after 100,000 assignment attempts the search stops with status `limit_reached`, so a huge
  impossible input cannot freeze the server.

### Statistics

| Statistic | Meaning |
|---|---|
| Assignment attempts | How many times an exam was placed into a slot |
| Backtracks | How many of those placements were undone because they led to a dead end |
| Values removed by forward checking | How many slots were removed from neighbouring exams' domains in total |
| Final solution status | `solved`, `no_solution` or `limit_reached` |

### Validation

`validator.py` checks the final schedule on its own, without using any solver data. For every pair of exams in
the same slot it lists the shared students. **Student exam clashes** counts every (exam pair, shared student)
combination, so two exams sharing S1 and S2 in the same slot count as 2 clashes. Exams with no slot are reported
as unscheduled.

---

## 5. Files and important functions

### `app.py` (Flask application and API routes)

| Function | Purpose |
|---|---|
| `InputError`, `input_error()` | A custom error. Whenever input is bad, it becomes an HTTP 400 reply `{"error": "..."}` |
| `clean_text()` | Trims text, collapses repeated spaces, rejects empty or non-text values |
| `read_body()` | Reads the JSON body and makes sure it is a JSON object |
| `parse_exams()` | Validates the exam list, rejects duplicate names, cleans student IDs and returns `{exam: [students]}` |
| `parse_slots()` | Validates the slot list and rejects duplicates |
| `parse_schedule()` | Checks that a submitted schedule only uses known exams and slots |
| `no_solution_message()` | Explains a failure, naming a student with more exams than there are slots |
| `index()` | `GET /`, serves the page |
| `health()` | `GET /api/health`, reports that the backend is running |
| `generate()` | `POST /api/generate`, runs the solver and then the validator |
| `validate()` | `POST /api/validate`, validates a schedule edited by hand |

### `solver.py` (CSP, backtracking, forward checking, statistics)

| Function / class | Purpose |
|---|---|
| `build_neighbours(exams)` | Finds which exams share students (the constraints) |
| `ExamTimetableCSP` | Holds variables, domains, neighbours and the three counters |
| `solve()` | Starts the search and returns status, schedule and statistics |
| `select_unassigned_exam()` | Picks the first unassigned exam in input order |
| `backtrack()` | The recursive backtracking search |
| `forward_check()` | Removes the chosen slot from unassigned neighbours and detects empty domains |
| `restore()` | Puts removed slots back at their original positions |
| `solve(exams, slots)` (module function) | Short helper used by `app.py` |

### `validator.py` (constraint validation)

| Function | Purpose |
|---|---|
| `validate_schedule(exams, schedule)` | Returns `valid`, `student_clashes`, `conflicts` and `unscheduled` |

### `templates/index.html`
The single-page dashboard: header, dashboard cards (Section A), Add Exams (B), Manage Time Slots (C),
Generate (D), Generated Timetable (E), Constraint Violations (F), AI Algorithm Statistics (G) and the
collapsible "How the AI Works" explanation (H).

### `static/style.css`
Light theme, navy headings, rounded cards, tables, buttons, alerts and a responsive layout for phones.

### `static/script.js`

| Function | Purpose |
|---|---|
| `SAMPLES` | The three built-in data sets |
| `state` | The in-memory exams, slots and latest results. `request` is a counter used to ignore stale replies |
| `addExam()`, `addSlot()` | Form validation (empty and duplicate entries) and adding |
| `renderInputs()` | Draws the exam and slot tables and updates the dashboard counts |
| `inputsChanged()` | Clears the old timetable whenever exams or slots change |
| `postJSON()` | Sends JSON to Flask and turns network or HTTP errors into readable messages |
| `generate()` | Calls `/api/generate`, shows the loading indicator, stores the results |
| `renderTimetable()`, `slotGroups()` | Draws the timetable grouped by slot and highlights clashing rows |
| `moveExam()` | Manual edit: calls `/api/validate` and shows the new result |
| `renderViolations()`, `renderStats()` | Sections F and G |
| `buildCSV()`, `exportCSV()` | Builds the CSV from the displayed timetable and downloads it |
| `checkBackend()` | Calls `/api/health` and shows "Backend connected" or "Backend offline" |

### `tests/test_scheduler.py`
22 automated tests for the solver, the validator and every API route (see Section 7).

---

## 6. API reference

All requests and responses are JSON.

### `GET /api/health`
```json
{ "status": "ok" }
```

### `POST /api/generate`
Request:
```json
{
  "exams": [
    { "name": "CS101", "students": ["S1", "S2", "S3"] },
    { "name": "MA101", "students": ["S2", "S4"] },
    { "name": "PH101", "students": ["S1", "S4", "S5"] },
    { "name": "EE101", "students": ["S3", "S5"] }
  ],
  "slots": ["Day 1 — 9:00 AM", "Day 1 — 1:00 PM", "Day 2 — 9:00 AM", "Day 2 — 1:00 PM"]
}
```
Response (`200`):
```json
{
  "status": "solved",
  "message": "Timetable generated: 4 exams placed using 3 of 4 time slots.",
  "schedule": {
    "CS101": "Day 1 — 9:00 AM", "MA101": "Day 1 — 1:00 PM",
    "PH101": "Day 2 — 9:00 AM", "EE101": "Day 1 — 1:00 PM"
  },
  "stats": { "assignment_attempts": 4, "backtracks": 0, "values_pruned": 5 },
  "validation": { "valid": true, "student_clashes": 0, "conflicts": [], "unscheduled": [] }
}
```
When no timetable exists, `status` is `"no_solution"` (or `"limit_reached"`), `schedule` and `validation` are
`null`, and `message` explains why. Statistics are still returned.

### `POST /api/validate`
Request: the same `exams` and `slots` plus `"schedule": {"CS101": "Day 1 — 9:00 AM", "MA101": "Day 1 — 9:00 AM"}`.
Response (`200`):
```json
{
  "validation": {
    "valid": false,
    "student_clashes": 1,
    "conflicts": [{ "exams": ["CS101", "MA101"], "slot": "Day 1 — 9:00 AM", "shared_students": ["S2"] }],
    "unscheduled": []
  }
}
```

### Errors
Invalid input returns HTTP `400` with a readable message, for example:
```json
{ "error": "No exams provided. Add at least one exam." }
```
Other messages include `No time slots provided. Add at least one time slot.`, `Duplicate exam name: cs101.`,
`Duplicate time slot: ...`, `Exam A needs at least one enrolled student.`,
`Exam CS101 uses an unknown time slot: ...` and `Request body must be a JSON object.`

---

## 7. Testing

### Automated tests

```bash
python -m unittest discover tests -v
```

| # | Required test case | Test(s) | Expected outcome |
|---|---|---|---|
| 1 | Valid timetable for the sample data | `test_sample_data_gives_valid_timetable`, `test_generate_sample` | `solved`, every exam scheduled, validator says valid |
| 2 | Two exams sharing a student get different slots | `test_exams_sharing_a_student_get_different_slots` | different slots |
| 3 | Three exams sharing one student cannot fit into two slots | `test_three_exams_one_student_two_slots_is_impossible`, `test_generate_reports_no_solution` | `no_solution`, message names student S1 |
| 4 | Missing exams or time slots | `test_missing_or_empty_input_rejected` | HTTP 400 with a clear message |
| 5 | Duplicate exams and time slots rejected | `test_duplicate_exams_and_slots_rejected` | HTTP 400 `Duplicate exam name` / `Duplicate time slot` |
| 6 | Forward checking removes slots from neighbours | `test_forward_checking_removes_slot_from_neighbours_only`, `test_forward_checking_detects_empty_domain` | slot removed from neighbours only; an empty domain is detected |
| 7 | Domains restored after backtracking | `test_restore_puts_values_back_in_original_order`, `test_domains_fully_restored_after_failed_search` | domains identical (same values, same order) to the start |
| 8 | Validator detects manually introduced conflicts | `test_detects_manually_introduced_conflict`, `test_validate_detects_manual_conflict` | `valid: false`, CS101 and MA101 share S2 |
| 9 | Frontend displays backend errors | checked in the browser (see below) | red message with the backend's text |
| 10 | CSV export contains the generated timetable | checked in the browser (see below) | CSV rows equal the displayed timetable |

Extra tests: exact statistics for the backtracking demo, the search limit, case-insensitive student IDs, a
non-JSON body, unknown exams or slots in `/api/validate`, and a **brute-force cross-check**. That last test
generates 2,000 random problems, tries every possible schedule, and confirms the solver finds a timetable
exactly when one exists.

### Browser checks (tests 9 and 10)

* **Backend errors:** click **Clear all**, then **Generate Timetable Using AI**. A red message shows the backend
  reply *"No exams provided. Add at least one exam."* Stop the server and click Generate again to see
  *"Cannot reach the Flask backend…"*.
* **CSV export:** generate a timetable, optionally move an exam, click **Export CSV** and open the file. Each row
  (Time Slot, Exam, Enrolled Students) matches the table on screen.

### Sample data sets and their real results

| Sample | Input | Expected result | Attempts | Backtracks | Values removed |
|---|---|---|---|---|---|
| Standard | CS101 (S1,S2,S3), MA101 (S2,S4), PH101 (S1,S4,S5), EE101 (S3,S5); 4 slots | Solved with 3 slots: CS101 → D1 9 AM; MA101, EE101 → D1 1 PM; PH101 → D2 9 AM | 4 | 0 | 5 |
| Backtracking demo | CS101 (S1), MA101 (S2), PH101 (S1,S3), EE101 (S2,S3); 2 slots | Solved after backtracking: CS101, EE101 → 9 AM; MA101, PH101 → 1 PM | 6 | 2 | 4 |
| Impossible | CS101 (S1,S2), MA101 (S1,S3), PH101 (S1,S4); 2 slots | No solution: S1 has 3 exams but only 2 slots exist | 4 | 4 | 6 |
| Standard with only 2 slots | Remove the two Day 2 slots | No solution: CS101, MA101 and PH101 all clash with each other | 4 | 4 | 8 |

---

## 8. Notes and limitations

* Data lives in browser memory. Refreshing the page reloads the sample data.
* The solver deliberately uses only plain backtracking with forward checking, as the project requires. It does
  not use MRV, the degree heuristic or optimisation, so it does not try to minimise the number of slots used or
  to spread exams out.
* Very large, heavily constrained inputs may hit the 100,000-attempt safety limit.

# Presentation Guide

## Part 1: Demonstration script (about 7 minutes)

**Before you start:** run `python app.py`, open http://127.0.0.1:5000 and check that the header badge says
**Backend connected**.

### 1. Introduce the problem (1 min)
> "Universities must schedule many exams into a few time slots. If two exams share even one student, they cannot
> be held at the same time. Doing this by hand is slow and error-prone, so we model it as a Constraint
> Satisfaction Problem and let an AI search algorithm solve it."

Point to the dashboard: 4 exams, 4 time slots, status *Not generated*.

### 2. Show the inputs (1 min)
* Point to the exam table: CS101 (S1, S2, S3), MA101 (S2, S4), PH101 (S1, S4, S5), EE101 (S3, S5).
* Add an exam live, for example `AI201` with `S6, S1`. The exam count changes to 5.
* Try adding `cs101` again to show the duplicate-name error, then try an empty field.
* Remove `AI201` again.

### 3. Generate the timetable (1.5 min)
* Click **Generate Timetable Using AI**.
> "The browser sends the exams and slots as JSON to our Flask backend. Python builds the CSP: exams are
> variables, slots are domains, and shared students are constraints. Backtracking with forward checking finds
> an assignment."
* Show the timetable grouped by slot: CS101 at Day 1 9 AM, MA101 and EE101 at Day 1 1 PM, PH101 at Day 2 9 AM.
> "MA101 and EE101 share no student, so they can safely share a slot."
* Show **Constraint Violations**: green, 0 clashes.
* Show **Statistics**: 4 attempts, 0 backtracks, 5 values removed.
> "Forward checking crossed out 5 slots from neighbouring exams. That look-ahead meant every guess worked, so no
> backtracking was needed."

### 4. Show backtracking (1.5 min)
* Choose **Sample: backtracking demo**, click **Load sample**, then **Generate**.
* Statistics: 6 attempts, **2 backtracks**, 4 values removed.
> "The solver first put CS101 and MA101 both at 9 AM. That looked fine, but PH101 then had to take 1 PM, which
> left EE101 with no slot: an empty domain. The solver undid the bad choices, restored the removed slots, moved
> MA101 to 1 PM and found a valid timetable."

### 5. Show an impossible problem (1 min)
* Choose **Sample: impossible**, load it, and generate.
* A red message appears: *Student S1 is enrolled in 3 exams but only 2 slots exist.*
> "The AI proves that no solution exists. It doesn't print a fake timetable."

### 6. Show the validator and CSV (1 min)
* Load the standard sample again and generate.
* In **Move exam**, move MA101 to *Day 1 — 9:00 AM*. The rows turn red: *CS101 and MA101 share S2*.
> "The validator is independent of the solver. It checks the actual schedule, so it catches the clash I just
> made."
* Click **Export CSV** and open the file to show it matches the screen.
* Optionally click **Clear all → Generate** to show the backend error message.

### 7. Close (30 s)
Open **How the AI Works** and summarise: CSP model → backtracking → forward checking → domain restoration →
validation.

---

## Part 2: Viva questions and answers

**1. What is a Constraint Satisfaction Problem?**
A problem defined by *variables*, a *domain* of possible values for each variable, and *constraints* that
restrict which combinations of values are allowed. A solution gives every variable a value without breaking any
constraint.

**2. What are the variables, domains and constraints in your project?**
Variables are the exams. Each exam's domain is the set of available time slots. The constraint is that two exams
sharing at least one student must be in different slots.

**3. How do you know which exams conflict?**
`build_neighbours()` compares every pair of exams once. If their student sets intersect, the two exams are
neighbours and must get different slots.

**4. What is backtracking search?**
A depth-first search that assigns one variable at a time. When an assignment cannot lead to a solution, it undoes
that assignment and tries the next value. If no value works, it returns to the previous variable.

**5. What is forward checking?**
After assigning a slot to an exam, it removes that slot from the domains of all *unassigned* exams that share a
student with it. If any domain becomes empty, the current branch cannot succeed, so the solver backtracks
immediately.

**6. Why does an empty domain cause backtracking?**
An empty domain means some exam has no slot left that avoids a clash. Whatever the solver does next, that exam
can never be placed, so continuing down this branch would only waste time.

**7. Why must domains be restored?**
The values were removed only because of the assignment that is being undone. Without restoring them, later
branches would wrongly believe those slots are unavailable and could miss valid solutions or report "no
solution" incorrectly.

**8. How does your code restore domains correctly?**
`forward_check()` records each removal as `(neighbour, position)`. `restore()` inserts the slot back at that
position. Undoing happens in reverse order of the search, so each domain returns exactly to its earlier state.
A test checks that after a failed search every domain matches its starting list.

**9. How is backtracking with forward checking better than plain backtracking?**
Plain backtracking only finds a conflict when it reaches the conflicting exam. Forward checking detects the
dead end as soon as a neighbour's domain becomes empty, which cuts off failing branches earlier.

**10. Which variable does your solver choose next?**
The first unassigned exam in the order the user entered them. The project deliberately avoids heuristics such
as MRV (minimum remaining values) or the degree heuristic.

**11. What do the statistics mean?**
*Assignment attempts* is how many times an exam was placed into a slot. *Backtracks* is how many of those
placements were undone. *Values removed by forward checking* is how many slots were crossed out of neighbouring
domains. *Final status* says whether a solution was found.

**12. Why do you need a separate validator if the solver is correct?**
Good engineering practice is never to trust a result blindly. The validator checks the final schedule
independently. It is also used for manual edits, which the solver never sees.

**13. How do the frontend and backend communicate?**
JavaScript `fetch()` sends JSON to Flask routes (`/api/generate`, `/api/validate`). Flask validates the input,
calls the Python solver and validator, and returns JSON that JavaScript renders without reloading the page.

**14. Why validate input on the backend when JavaScript already validates it?**
Anyone can send a request directly to the API, bypassing the browser. The backend is the only place we can be
sure the data is checked.

**15. What happens when there are not enough time slots?**
The search explores all options, fails, and returns `no_solution`. The API explains the problem, for example by
naming a student enrolled in more exams than there are slots.

**16. What is the time complexity?**
In the worst case backtracking is exponential: about *d<sup>n</sup>* for *n* exams and *d* slots. Forward checking
prunes many branches in practice but does not change the worst case. A safety limit of 100,000 attempts stops
extremely hard inputs.

**17. Is this problem related to graph colouring?**
Yes. Exams are vertices, an edge joins two exams that share a student, and slots are colours. A valid timetable
is a colouring in which no edge joins two vertices of the same colour.

**18. How did you test the solver?**
22 automated tests cover each required case. One test generates 2,000 random problems, solves each by brute force
(trying every possible schedule), and confirms the solver finds a timetable exactly when one exists.

**19. Why didn't you use a database?**
The project only needs one session of in-memory data. The browser holds the data and sends it with each request,
so the backend stays simple and stateless. A database could be added later to save timetables.

**20. How could the project be extended?**
Add MRV or degree heuristics for speed, soft constraints (spreading a student's exams across days), room
capacities, invigilator availability, or a database for saving timetables.

"""AI solver: exam timetabling as a Constraint Satisfaction Problem (CSP).

Variables  : the exams
Domains    : the time slots each exam can still use
Constraint : two exams that share at least one student must get different slots

Search     : Backtracking, always choosing the first unassigned exam in input order
Inference  : Forward Checking after every assignment
"""

from itertools import combinations

MAX_ATTEMPTS = 100_000  # safety stop so a huge impossible input cannot freeze the server


class SearchLimitReached(Exception):
    """Raised when the solver has tried MAX_ATTEMPTS assignments without finishing."""


def build_neighbours(exams):
    """Return {exam: [exams that share at least one student with it]}."""
    neighbours = {exam: [] for exam in exams}
    for first, second in combinations(exams, 2):
        if set(exams[first]) & set(exams[second]):
            neighbours[first].append(second)
            neighbours[second].append(first)
    return neighbours


class ExamTimetableCSP:
    def __init__(self, exams, slots, max_attempts=MAX_ATTEMPTS):
        """exams: {exam: [student ids]} in input order, slots: [slot labels]."""
        self.variables = list(exams)
        self.domains = {exam: list(slots) for exam in exams}
        self.neighbours = build_neighbours(exams)
        self.max_attempts = max_attempts
        self.attempts = 0    # how many times an exam was placed into a slot
        self.backtracks = 0  # how many of those placements had to be undone
        self.pruned = 0      # how many domain values forward checking removed

    def solve(self):
        """Run the search and return the status, the schedule (or None) and the statistics."""
        try:
            schedule = self.backtrack({})
            status = "solved" if schedule is not None else "no_solution"
        except SearchLimitReached:
            schedule, status = None, "limit_reached"
        return {
            "status": status,
            "schedule": schedule,
            "stats": {
                "assignment_attempts": self.attempts,
                "backtracks": self.backtracks,
                "values_pruned": self.pruned,
            },
        }

    def select_unassigned_exam(self, assignment):
        """Return the first exam (in input order) without a slot, or None when all have one."""
        for exam in self.variables:
            if exam not in assignment:
                return exam
        return None

    def backtrack(self, assignment):
        """Recursive backtracking search. Returns a complete {exam: slot} assignment or None."""
        exam = self.select_unassigned_exam(assignment)
        if exam is None:
            return assignment

        # Forward checking has already removed every slot used by an assigned neighbour,
        # so each slot still in this domain is consistent with the current assignment.
        for slot in list(self.domains[exam]):
            if self.attempts >= self.max_attempts:
                raise SearchLimitReached
            self.attempts += 1
            assignment[exam] = slot

            removed, ok = self.forward_check(exam, slot, assignment)
            if ok:
                result = self.backtrack(assignment)
                if result is not None:
                    return result

            # This slot led to a dead end: undo it, restore the domains, try the next slot.
            self.restore(slot, removed)
            del assignment[exam]
            self.backtracks += 1

        return None

    def forward_check(self, exam, slot, assignment):
        """Remove `slot` from every unassigned exam that shares a student with `exam`.

        Returns (removed, ok):
          removed - (neighbour, position) pairs, so restore() can undo exactly what was removed
          ok      - False as soon as some neighbour has no slot left (an empty domain)
        """
        removed = []
        for neighbour in self.neighbours[exam]:
            if neighbour in assignment or slot not in self.domains[neighbour]:
                continue
            position = self.domains[neighbour].index(slot)
            del self.domains[neighbour][position]
            removed.append((neighbour, position))
            self.pruned += 1
            if not self.domains[neighbour]:
                return removed, False
        return removed, True

    def restore(self, slot, removed):
        """Put `slot` back into each pruned domain at its original position."""
        for neighbour, position in removed:
            self.domains[neighbour].insert(position, slot)


def solve(exams, slots, max_attempts=MAX_ATTEMPTS):
    """Build the CSP for the given exams and slots and solve it."""
    return ExamTimetableCSP(exams, slots, max_attempts).solve()

// Browser side of the scheduler: keeps exams and slots in memory,
// sends them to the Flask API and shows the solver's real results.

const SAMPLES = {
  standard: {
    exams: [
      { name: "CS101", students: ["S1", "S2", "S3"] },
      { name: "MA101", students: ["S2", "S4"] },
      { name: "PH101", students: ["S1", "S4", "S5"] },
      { name: "EE101", students: ["S3", "S5"] },
    ],
    slots: ["Day 1 — 9:00 AM", "Day 1 — 1:00 PM", "Day 2 — 9:00 AM", "Day 2 — 1:00 PM"],
  },
  // CS101 = 9 AM first looks fine, but forces a dead end later, so the solver must backtrack.
  backtracking: {
    exams: [
      { name: "CS101", students: ["S1"] },
      { name: "MA101", students: ["S2"] },
      { name: "PH101", students: ["S1", "S3"] },
      { name: "EE101", students: ["S2", "S3"] },
    ],
    slots: ["Day 1 — 9:00 AM", "Day 1 — 1:00 PM"],
  },
  // Student S1 takes all three exams but there are only two slots.
  impossible: {
    exams: [
      { name: "CS101", students: ["S1", "S2"] },
      { name: "MA101", students: ["S1", "S3"] },
      { name: "PH101", students: ["S1", "S4"] },
    ],
    slots: ["Day 1 — 9:00 AM", "Day 1 — 1:00 PM"],
  },
};

const STATUS_TEXT = {
  solved: "Solution found",
  no_solution: "No solution exists",
  limit_reached: "Search limit reached",
};

// `request` numbers each API call so answers that arrive after the inputs changed are ignored.
const state = { exams: [], slots: [], schedule: null, validation: null, stats: null, request: 0 };

const $ = (id) => document.getElementById(id);
const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;
const cleanText = (text) => text.trim().replace(/\s+/g, " ");
const sameText = (a, b) => a.toLowerCase() === b.toLowerCase();

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

// "13:30" (from <input type="time">) -> "1:30 PM"
function formatTime(value) {
  const [hours, minutes] = value.split(":").map(Number);
  return `${hours % 12 || 12}:${String(minutes).padStart(2, "0")} ${hours < 12 ? "AM" : "PM"}`;
}

async function postJSON(url, body) {
  let response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error("Cannot reach the Flask backend. Make sure \"python app.py\" is running.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Server error (HTTP ${response.status}).`);
  return data;
}

async function checkBackend() {
  const badge = $("backend-status");
  try {
    const response = await fetch("/api/health");
    if (!response.ok) throw new Error();
    badge.textContent = "Backend connected";
    badge.className = "badge ok";
  } catch {
    badge.textContent = "Backend offline";
    badge.className = "badge bad";
  }
}

function setStatus(text, tone) {
  $("schedule-status").textContent = text;
  $("schedule-status").dataset.tone = tone;
}

function showMessage(text, tone) {
  const box = $("message");
  box.textContent = text;
  box.className = `alert alert-${tone}`;
  box.hidden = !text;
}

/* ---------- Sections B and C: exams and time slots ---------- */

function addExam(event) {
  event.preventDefault();
  const name = cleanText($("exam-name").value);
  const ids = $("exam-students").value.split(",").map((id) => cleanText(id).toUpperCase()).filter(Boolean);
  const students = [...new Set(ids)];

  let error = "";
  if (!name) error = "Enter an exam code or name.";
  else if (state.exams.some((exam) => sameText(exam.name, name))) error = `Exam "${name}" already exists.`;
  else if (!students.length) error = "Enter at least one student ID, e.g. S1, S2.";
  $("exam-error").textContent = error;
  if (error) return;

  state.exams.push({ name, students });
  event.target.reset();
  $("exam-name").focus();
  inputsChanged();
}

function addSlot(event) {
  event.preventDefault();
  const day = cleanText($("slot-day").value);
  const time = $("slot-time").value;
  const label = `${day} — ${time && formatTime(time)}`;

  let error = "";
  if (!day) error = "Enter a day or date, e.g. Day 1.";
  else if (!time) error = "Choose a start time.";
  else if (state.slots.some((slot) => sameText(slot, label))) error = `Slot "${label}" already exists.`;
  $("slot-error").textContent = error;
  if (error) return;

  state.slots.push(label);
  event.target.reset();
  $("slot-day").focus();
  inputsChanged();
}

function studentCell(students) {
  const cell = el("td");
  cell.append(...students.map((id) => el("span", id, "chip")));
  return cell;
}

function removeCell(label, onRemove) {
  const cell = el("td", undefined, "actions");
  const button = el("button", "Remove", "btn btn-small btn-danger");
  button.type = "button";
  button.setAttribute("aria-label", label);
  button.addEventListener("click", onRemove);
  cell.append(button);
  return cell;
}

function fillTable(tbodyId, rows, columns, emptyText) {
  if (!rows.length) {
    const cell = el("td", emptyText, "empty-row");
    cell.colSpan = columns;
    rows = [el("tr")];
    rows[0].append(cell);
  }
  $(tbodyId).replaceChildren(...rows);
}

function renderInputs() {
  const examRows = state.exams.map((exam, index) => {
    const row = el("tr");
    row.append(
      el("td", exam.name, "strong"),
      studentCell(exam.students),
      removeCell(`Remove exam ${exam.name}`, () => { state.exams.splice(index, 1); inputsChanged(); }),
    );
    return row;
  });
  fillTable("exam-table", examRows, 3, "No exams yet. Add one above.");

  const slotRows = state.slots.map((slot, index) => {
    const row = el("tr");
    row.append(
      el("td", String(index + 1)),
      el("td", slot, "strong"),
      removeCell(`Remove slot ${slot}`, () => { state.slots.splice(index, 1); inputsChanged(); }),
    );
    return row;
  });
  fillTable("slot-table", slotRows, 3, "No time slots yet. Add one above.");

  $("exam-count").textContent = state.exams.length;
  $("slot-count").textContent = state.slots.length;
}

// Any change to exams or slots makes the old timetable meaningless, so clear it.
function inputsChanged() {
  const hadResult = state.stats !== null;
  state.request++;
  state.schedule = state.validation = state.stats = null;
  renderInputs();
  renderResults();
  setStatus(hadResult ? "Inputs changed — generate again" : "Not generated", hadResult ? "warning" : "neutral");
  showMessage(hadResult ? "Exams or time slots changed, so the previous timetable was cleared." : "", "info");
}

function loadSample(name) {
  const sample = structuredClone(SAMPLES[name]);
  state.exams = sample.exams;
  state.slots = sample.slots;
  inputsChanged();
}

/* ---------- Section D: generate ---------- */

function resultStatus(data) {
  if (data.status === "no_solution") return ["No valid timetable", "error"];
  if (data.status === "limit_reached") return ["Search stopped", "warning"];
  return data.validation.valid ? ["Timetable ready", "success"] : ["Timetable has clashes", "error"];
}

async function generate() {
  const request = ++state.request;
  state.schedule = state.validation = state.stats = null;
  renderResults();
  showMessage("", "info");
  setStatus("Generating…", "info");
  $("generate-btn").disabled = true;
  $("loading").hidden = false;

  try {
    const data = await postJSON("/api/generate", { exams: state.exams, slots: state.slots });
    if (request !== state.request) return;
    state.schedule = data.schedule;
    state.validation = data.validation;
    state.stats = { ...data.stats, status: data.status };
    const [text, tone] = resultStatus(data);
    setStatus(text, tone);
    showMessage(data.message, tone);
  } catch (error) {
    if (request !== state.request) return;
    setStatus("Error", "error");
    showMessage(error.message, "error");
  } finally {
    $("generate-btn").disabled = false;
    $("loading").hidden = true;
    renderResults();
  }
}

/* ---------- Section E: timetable, manual edits and CSV ---------- */

// [{ slot, exams: [...] }] in slot order, skipping slots that hold no exam.
function slotGroups() {
  return state.slots
    .map((slot) => ({ slot, exams: state.exams.filter((exam) => state.schedule[exam.name] === slot) }))
    .filter((group) => group.exams.length);
}

function slotSelect(exam) {
  const cell = el("td");
  const select = el("select");
  select.setAttribute("aria-label", `Time slot for ${exam.name}`);
  for (const slot of state.slots) select.append(new Option(slot, slot, false, slot === state.schedule[exam.name]));
  select.addEventListener("change", () => moveExam(exam.name, select.value));
  cell.append(select);
  return cell;
}

function renderTimetable() {
  const box = $("timetable");
  $("export-btn").disabled = !state.schedule;
  if (!state.schedule) {
    box.replaceChildren(el("p", "No timetable yet. Click “Generate Timetable Using AI”.", "empty"));
    return;
  }

  const clashing = new Set((state.validation?.conflicts ?? []).flatMap((conflict) => conflict.exams));
  const body = el("tbody");
  for (const group of slotGroups()) {
    group.exams.forEach((exam, index) => {
      const row = el("tr", undefined, clashing.has(exam.name) ? "clash" : "");
      if (index === 0) {
        const slotCell = el("td", group.slot, "slot-cell");
        slotCell.rowSpan = group.exams.length;
        row.append(slotCell);
      }
      row.append(el("td", exam.name, "strong"), studentCell(exam.students), slotSelect(exam));
      body.append(row);
    });
  }

  const table = el("table");
  table.innerHTML = "<thead><tr><th>Time slot</th><th>Exam</th><th>Enrolled students</th><th>Move exam</th></tr></thead>";
  table.append(body);
  const wrap = el("div", undefined, "table-wrap");
  wrap.append(table);
  box.replaceChildren(wrap);
}

async function moveExam(examName, slot) {
  const request = ++state.request;
  state.schedule = { ...state.schedule, [examName]: slot };
  state.validation = null;
  setStatus("Validating edit…", "info");
  renderTimetable();
  renderViolations();

  try {
    const data = await postJSON("/api/validate", { exams: state.exams, slots: state.slots, schedule: state.schedule });
    if (request !== state.request) return;
    state.validation = data.validation;
    const tone = data.validation.valid ? "success" : "error";
    setStatus(data.validation.valid ? "Edited — still valid" : "Edited — clashes found", tone);
    showMessage(`You moved ${examName} to ${slot}. The backend validator re-checked the whole timetable.`, tone);
  } catch (error) {
    if (request !== state.request) return;
    setStatus("Error", "error");
    showMessage(error.message, "error");
  }
  renderTimetable();
  renderViolations();
}

function buildCSV() {
  const rows = [["Time Slot", "Exam", "Enrolled Students"]];
  for (const group of slotGroups()) {
    for (const exam of group.exams) rows.push([group.slot, exam.name, exam.students.join(", ")]);
  }
  return rows.map((row) => row.map((value) => `"${value.replace(/"/g, '""')}"`).join(",")).join("\r\n");
}

function exportCSV() {
  // The BOM (﻿) makes Excel read the file as UTF-8, so "—" in slot names displays correctly.
  const url = URL.createObjectURL(new Blob(["﻿" + buildCSV()], { type: "text/csv;charset=utf-8" }));
  const link = el("a");
  link.href = url;
  link.download = "exam-timetable.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/* ---------- Sections F and G: violations and statistics ---------- */

function renderViolations() {
  const box = $("violations");
  const result = state.validation;
  if (!result) {
    box.replaceChildren(el("p", state.schedule ? "Validating…" : "Generate a timetable to check it for clashes.", "empty"));
    return;
  }

  const summary = result.valid
    ? el("div", "Valid timetable — no student has two exams at the same time.", "alert alert-success")
    : el("div", "Constraint violated — some students have two exams at the same time.", "alert alert-error");
  const facts = el("ul", undefined, "facts");
  facts.append(
    el("li", `Student exam clashes: ${result.student_clashes}`),
    el("li", `Conflicting exam pairs: ${result.conflicts.length}`),
  );
  const problems = result.conflicts.map((conflict) =>
    el("li", `${conflict.exams.join(" and ")} are both at ${conflict.slot} — shared students: ${conflict.shared_students.join(", ")}`));
  if (result.unscheduled.length) problems.push(el("li", `Not scheduled: ${result.unscheduled.join(", ")}`));

  box.replaceChildren(summary, facts);
  if (problems.length) {
    const list = el("ul", undefined, "conflict-list");
    list.append(...problems);
    box.append(list);
  }
}

function renderStats() {
  const stats = state.stats;
  $("stat-attempts").textContent = stats ? stats.assignment_attempts : "–";
  $("stat-backtracks").textContent = stats ? stats.backtracks : "–";
  $("stat-pruned").textContent = stats ? stats.values_pruned : "–";
  $("stat-status").textContent = stats ? STATUS_TEXT[stats.status] : "–";
  $("stats-summary").textContent = stats
    ? `In simple words: the solver placed an exam into a slot ${plural(stats.assignment_attempts, "time")}, ` +
      `undid ${plural(stats.backtracks, "placement")} that led to a dead end, and forward checking crossed out ` +
      `${plural(stats.values_pruned, "slot")} from the domains of exams that share students.`
    : "Statistics from the real solver run appear here after you generate a timetable.";
}

function renderResults() {
  renderTimetable();
  renderViolations();
  renderStats();
}

/* ---------- Start-up ---------- */

$("exam-form").addEventListener("submit", addExam);
$("slot-form").addEventListener("submit", addSlot);
$("generate-btn").addEventListener("click", generate);
$("sample-btn").addEventListener("click", () => loadSample($("sample-select").value));
$("clear-btn").addEventListener("click", () => {
  state.exams = [];
  state.slots = [];
  inputsChanged();
});
$("export-btn").addEventListener("click", exportCSV);

loadSample("standard");
checkBackend();

# 02 — Requirements Specification

## 1. Actors

| Actor | Type | Description |
|-------|------|-------------|
| **Student** | Human | Does assigned labs, runs twins, asks the tutor, submits work |
| **Teacher** | Human | Creates courses and labs, assigns them to groups, reviews work, reads analytics |
| **Admin** | Human | Manages users, the twin catalog and the system |
| **AI Tutor** | System | LLM agent that answers student questions using course materials and twin state |
| **Real experiment** | External | A real pendulum (or other object) whose measurements a student records, e.g. with a phone (phyphox), and imports as CSV |
| **Scheduler** | System | Background jobs: document ingestion, grading, mastery updates, deadline closing |

## 2. Use case diagram

```mermaid
flowchart LR
    S([Student])
    T([Teacher])
    A([Admin])
    AI([AI Tutor])
    D([Real experiment data])

    subgraph TwinLab
        UC1[UC-01 Log in / profile]
        UC2[UC-02 Browse courses and assigned labs]
        UC3[UC-03 Run lab on digital twin]
        UC4[UC-04 Compare the twin with real measurements]
        UC5[UC-05 Ask AI tutor]
        UC6[UC-06 Submit lab answers]
        UC7[UC-07 View mastery and recommendations]
        UC8[UC-08 Manage course, modules, skills]
        UC9[UC-09 Upload course materials]
        UC10[UC-10 Create lab - manual or AI draft]
        UC11[UC-11 Assign lab to group]
        UC12[UC-12 Review submissions]
        UC13[UC-13 View group analytics / live monitor]
        UC14[UC-14 Manage users and groups]
        UC15[UC-15 Manage twin catalog]
        UC16[UC-16 Calibrate the twin to measurements]
        UC17[UC-17 Detect anomalies]
    end

    S --- UC1 & UC2 & UC3 & UC4 & UC5 & UC6 & UC7 & UC16
    T --- UC1 & UC8 & UC9 & UC10 & UC11 & UC12 & UC13 & UC16
    A --- UC1 & UC14 & UC15
    UC5 -.-> AI
    UC4 -.-> D
    UC16 -.-> D
    UC4 -. includes .-> UC17
    UC3 -. extends .-> UC5
```

## 3. Use case list

| ID | Name | Primary actor | Priority |
|----|------|---------------|----------|
| UC-01 | Log in, edit profile, switch language | All | M |
| UC-02 | Browse courses, see assigned labs and deadlines | Student | M |
| UC-03 | Run lab on digital twin (simulation mode) | Student | M |
| UC-04 | Compare the twin with real measurements (import CSV, overlay, residuals) | Student | M |
| UC-05 | Ask AI tutor | Student | M |
| UC-06 | Submit lab answers and see auto-check | Student | M |
| UC-07 | View skill mastery and recommended next lab | Student | S |
| UC-08 | Manage course, modules, skills graph | Teacher | M |
| UC-09 | Upload course materials for the tutor | Teacher | M |
| UC-10 | Create lab (manual or AI draft), tasks, variant rules | Teacher | M |
| UC-11 | Assign lab to group with dates and tutor mode | Teacher | M |
| UC-12 | Review submissions (AI-suggested score, override, comment) | Teacher | M |
| UC-13 | Group analytics, live session monitor | Teacher | S |
| UC-14 | Manage users and groups (CSV import) | Admin | M |
| UC-15 | Manage twin catalog (enable models, versions) | Admin | S |
| UC-16 | Calibrate the twin to imported measurements | Student, Teacher | S |
| UC-17 | Detect and show where measurements and twin diverge | System | S |

## 4. Detailed use cases

### UC-03 Run lab on digital twin

| Field | Value |
|-------|-------|
| Actor | Student |
| Precondition | Student is in a group with an open assignment for this lab |
| Trigger | Student clicks **Start lab** on an assignment |
| Postcondition | A lab session exists; runs, telemetry and control events are stored |

**Main flow**
1. System creates (or resumes) a `lab_session` and loads the student's `lab_variant` parameters.
2. System opens the Workspace: instructions, tasks, 3D twin, controls (pre-filled with the variant), charts.
3. Student clicks **Run** → system creates a `twin_run`, starts the simulation, streams state over WebSocket.
4. Student changes a parameter → system validates it against the parameter schema, applies it, logs a `control_event`.
5. Student clicks **Stop** → run is closed; summary metrics (period, overshoot, settling time…) are computed and shown.
6. Student repeats steps 3–5 as needed, then goes to UC-06.

**Alternative flows**
- 4a. Value outside allowed range → control is rejected, UI shows the allowed range.
- 3a. Connection lost → client reconnects. The server keeps the run paused for up to 60 s, then stops it.
- Locked parameters (teacher marked them fixed in the variant) cannot be changed.

### UC-04 Compare the twin with real measurements

No custom hardware: the "physical side" is a real experiment the student records (scope decision
of 2026-10-05, see [01](01_pm.md)).

**Main flow**
1. Student records a real pendulum, e.g. a phone hung as a pendulum with **phyphox** (gyroscope,
   ≥ 100 Hz), or takes θ(t) / period data from the physical lab, and exports a CSV.
2. In the workspace the student picks **Real data → Import**, uploads the CSV and maps its columns
   (time, signal, units). The system validates it (monotonic time, length, units).
3. The measurements are stored as telemetry with source = `device` and drawn over the twin's curve
   for the same parameters (source = `sim`).
4. **Calibrate** (UC-16): the twin's free parameters (e.g. L, b, θ₀) are fitted to the data by
   nonlinear least squares; fitted values, their uncertainty and the fit error are shown.
5. The residual `measured − simulated` is shown under the chart; segments beyond the threshold are
   flagged (UC-17). Results can be cited in the lab's answers or conclusion.

**Alternative flows**
- 2a. File unreadable, wrong columns or too short → explained error, nothing stored.
- 4a. Fit does not converge or parameters hit their bounds → shown as such with the best attempt.

### UC-05 Ask AI tutor

**Main flow**
1. Student opens the tutor drawer in the Workspace and types a question (any of RU/KZ/EN).
2. System builds context: lab objectives, current task, snapshot of twin state + metrics, retrieved course chunks, chat history.
3. LLM answers, streamed token by token, with citations to materials (document + page).
4. If the LLM proposes parameter changes, the UI shows a **Proposed change** card. The student clicks **Apply**, which runs UC-03 step 4.
5. Messages are stored. The teacher can read them in analytics.

**Business rules**
- Tutor mode per assignment: `off` / `hints` (no final numeric answers, Socratic) / `full`.
- The tutor never gets the expected answers of graded tasks in its context.
- Rate limit: 30 messages per student per hour (configurable).

### UC-10 Create lab (with AI draft)

**Main flow**
1. Teacher picks course module and twin model, enters topic, objectives (optional), difficulty and number of tasks.
2. Teacher clicks **Generate with AI** → system returns a structured draft: objectives, step-by-step instructions, tasks (type, prompt, `answer_expr` written in model parameters, skill), rubric for the written conclusion.
3. System **validates** every `answer_expr`: it must parse, use only known parameters, and give a finite value for the default parameters.
4. Teacher edits anything and sets variant rules (which parameters vary, ranges, steps).
5. Teacher clicks **Preview as student**, then **Publish**.

## 5. Functional requirements

### FR-A Accounts and organization
- **FR-A1** Email + password login; JWT access token (15 min) + refresh token (7 days, httpOnly cookie).
- **FR-A2** Roles: `student`, `teacher`, `admin`; role-based access on every endpoint.
- **FR-A3** Admin can bulk-import students from CSV (`full_name,email,group`).
- **FR-A4** UI language per user: `ru`, `kk`, `en`.

### FR-B Courses and content
- **FR-B1** Teacher CRUD for courses, modules, skills, skill prerequisites.
- **FR-B2** Teacher uploads PDF / DOCX / MD materials (≤ 50 MB each). The system extracts text, chunks and embeds it, and shows status `processing → ready / failed`.

### FR-C Labs and assignments
- **FR-C1** Lab = twin model + objectives + instructions + ordered tasks + variant rules + mode (`simulation` / `real_data` / `any`).
- **FR-C2** Task types: `numeric` (answer expression + tolerance %), `choice`, `text` (rubric), `observation` (student picks a point/interval on a chart), `goal` (target run metrics, e.g. overshoot < 5 %, checked against a run the student selects).
- **FR-C3** Assignment = lab + group + opens_at + due_at + tutor mode + max attempts.
- **FR-C4** Each student gets a deterministic variant (seeded by assignment + student id) inside the teacher's ranges.
- **FR-C5** AI lab draft generation (UC-10) with server-side validation of expressions.

### FR-D Twin engine and workspace
- **FR-D1** Twin models are registered in a catalog with a JSON Schema of parameters (type, unit, min, max, step, default) and a list of output signals.
- **FR-D2** Server runs each active twin run at a fixed physics step (default 1–10 ms per model) and streams frames at 20–30 Hz.
- **FR-D3** Controls: start, pause, resume, reset, set parameter(s), set input (setpoint / load / duty).
- **FR-D4** All telemetry and control events are stored. Runs can be replayed and exported as CSV.
- **FR-D5** Run summary metrics are computed per model (e.g. period, energy loss, overshoot, rise/settling time, steady-state error, time constant).
- **FR-D6** Overlay up to 3 runs on one chart for comparison.
- **FR-D7** Fault injection (teacher-configurable): sensor noise, sensor bias, actuator saturation, parameter drift.

### FR-E Real measurements (no custom hardware)
- **FR-E1** Import measurements as CSV (phyphox export or a generic `time, value` table) with column
  mapping and units; up to 10 MB / 200 000 rows.
- **FR-E2** Imported series are stored as telemetry (source = `device`) linked to the lab session.
- **FR-E3** Overlay: measured and simulated signals on the same chart, aligned in time.
- **FR-E4** Calibration: fit the twin's free parameters to the measurements (nonlinear least
  squares); store fitted values, uncertainty and error with the session.
- **FR-E5** Residual-based anomaly flags on imported data (and on simulated runs with injected faults).

### FR-F Assessment
- **FR-F1** Numeric answers are graded automatically: `|answer − expected| ≤ tolerance% · |expected|`, where `expected` is evaluated from `answer_expr` with the student's variant parameters.
- **FR-F2** Text conclusions get an AI rubric score + feedback, marked as *suggested* until a teacher confirms.
- **FR-F3** Teacher can override any score and leave a comment. The student sees the final score and feedback.
- **FR-F4** Late submissions are accepted but flagged.

### FR-G AI tutor
- **FR-G1** Chat inside the workspace, streaming responses, Markdown + LaTeX rendering.
- **FR-G2** Context includes twin state snapshot and retrieved materials. Answers cite sources.
- **FR-G3** Tools: read twin state, read run metrics, search materials, propose parameter changes (student confirms), highlight a chart interval.
- **FR-G4** Respects tutor mode and never sees expected answers.
- **FR-G5** Per-student rate limit. Token usage is logged per message.

### FR-H Adaptive learning and analytics
- **FR-H1** Each task is linked to one skill. On grading, BKT updates `p_mastery` for that student + skill.
- **FR-H2** Recommendation: the next lab whose skills are below the mastery threshold (0.95) and whose prerequisites are mastered.
- **FR-H3** Teacher analytics: group × skill heatmap, submission stats per task, time on task, tutor usage, at-risk list.
- **FR-H4** Live monitor: list of active sessions of a group with mini-charts and status.

## 6. Non-functional requirements

| ID | Category | Requirement |
|----|----------|-------------|
| NFR-1 | Performance | Control → visible change < 150 ms p95 (LAN); stream 20–30 fps without gaps |
| NFR-2 | Performance | REST p95 < 300 ms (except AI endpoints); tutor first token < 3 s |
| NFR-3 | Scalability | ≥ 50 concurrent twin runs on 4 vCPU / 8 GB; engine workers scale horizontally |
| NFR-4 | Availability | 99 % during pilot hours; daily DB backup, 14-day retention |
| NFR-5 | Security | HTTPS only; bcrypt/argon2 password hashes; JWT; RBAC; input validation (Pydantic); rate limits; upload type/size checks; OWASP Top-10 checklist |
| NFR-6 | Privacy | Store only name, email, group. Only lab text and student messages go to the LLM (no email or ids). Pilot consent form |
| NFR-7 | Usability | SUS ≥ 70; a first-time student finishes the demo lab without help in ≤ 15 min |
| NFR-8 | i18n | All UI strings in RU / KZ / EN; tutor answers in the language of the question |
| NFR-9 | Compatibility | Latest Chrome, Edge, Firefox, Safari; WebGL 2. Works at ≥ 1280×720, usable on tablets |
| NFR-10 | Accessibility | Keyboard-operable controls, sufficient contrast, chart data downloadable as CSV |
| NFR-11 | Maintainability | Typed code (mypy / TS strict); ≥ 70 % unit-test coverage for engine, grading, BKT; OpenAPI docs |
| NFR-12 | Extensibility | A new twin = 1 Python model class + 1 React scene component + catalog entry. No changes to core |
| NFR-13 | Data quality | Imported measurements are validated (units, sampling rate, gaps); fits report uncertainty, not just a value |
| NFR-14 | Observability | Structured logs, request ids, Prometheus metrics (active runs, tick lag, WS clients, LLM tokens) |

## 7. Constraints and assumptions

- Development by 1–2 students in ~7 months. No hardware budget: real data comes from phones and the physical lab.
- University network may block uncommon ports, so everything is served via HTTPS 443 (WebSocket included).
- The LLM needs internet access. If it is unavailable, the platform still works and only the tutor is disabled.

# 10 — MVP Implementation Plan

Concrete, step-by-step plan to reach **M3 (MVP)** from [01_pm.md](01_pm.md):

> A student can log in, open the pendulum lab, run it, submit answers, and see an auto score.

This is one thin vertical slice through every layer: DB → engine → WebSocket → 3D/charts → grading.
Everything else (AI, DC motor, thermal chamber, real-data mode, BKT, analytics) is built on top of it later.
No hardware is built (scope decision of 2026-10-05, [01](01_pm.md)): twins are compared with imported real measurements.

## 1. MVP scope

| In the MVP | Not in the MVP (later phase) |
|------------|------------------------------|
| Email/password login, roles `student` / `teacher` (admin = seed script) | User management UI, CSV import (P2 end) |
| One seeded course → module → **Lab 1: Pendulum period** | Course/lab editor UI, AI lab drafts (P3) |
| Assignment to a seeded group, per-student **variants** | Assignment UI for teachers (P2 end) |
| **Pendulum twin**: server engine, WebSocket stream, 3D scene, live chart, controls from `param_schema` | DC motor (P3), thermal chamber + real-data mode (P4) |
| Run start / pause / reset / stop, live param change, run metrics | Speed ×N, fault injection, run compare overlay |
| Telemetry + control events stored, CSV export | Replay player (P2 end) |
| Tasks: `numeric` + `choice`, submit, **instant auto-check** against the variant | `text` / `observation` / `goal` tasks, AI grading (P3) |
| Student results page; teacher sees a submissions table | Review/override UI, analytics (P3–P4) |
| UI in RU + EN (i18n keys from day one) | KZ translation (before pilot) |
| `docker compose up` + seed = working demo | VPS deploy (optional at the end of MVP) |

## 2. MVP shortcuts (deliberate, reversible)

| Full design ([03](03_architecture.md)) | MVP | Why it's safe to change later |
|----------------------------------------|-----|-------------------------------|
| Separate `twin-engine` process + Redis | Engine runs **inside the API process** as asyncio tasks (single uvicorn worker) | API code talks to an `EngineClient` interface. In P3/P4 it's swapped for a Redis-backed client without touching routes or frontend |
| Lab editor UI | Labs are **YAML files** loaded by the seed script | Same tables. The editor later writes the same rows |
| 28 tables | **16 tables** (see Step 3) | Other tables arrive with their features via new Alembic migrations |
| Refresh-token rotation, rate limits | Access JWT (60 min) + refresh cookie, no rotation yet | Added in P2 hardening |

## 3. Decisions (defaults chosen)

| Question | Default | Why |
|----------|---------|-----|
| Repo | **Monorepo** in `~/Desktop/dimploma` (rename to `twinlab` anytime). Docs already in `docs/` | One place for code + thesis docs |
| Python | 3.12, `uv` for deps, ruff + mypy + pytest | Fast, standard |
| Expression evaluation for answers | Own **AST-based evaluator** (`app/assessment/expressions.py`) with a name/function whitelist | Safe: never calls `eval`, which matters once AI drafts expressions. (SymPy's `sympify` uses `eval` internally.) |
| Physics step / stream rate | dt = 1 ms, frames at 30 fps (batched 1 frame per message) | Smooth, cheap for the pendulum |
| Telemetry storage | Timescale hypertable from the start (compression policy later) | Same image as the final design |
| 3D | React Three Fiber + drei | Matches [07](07_frontend.md) |
| Chart | uPlot | Matches [07](07_frontend.md) |
| API types on frontend | `openapi-typescript` from FastAPI `/openapi.json` | No hand-written types |
| LLM provider (Step 10) | **OpenAI** Responses API, `gpt-5-mini` (env `OPENAI_MODEL`), behind `app/llm/` | The owner already has an OpenAI key (used in kz_quiz). The adapter keeps a provider switch cheap |

## 4. Steps

Estimates are working days for one person. Total ≈ **35–40 days** (~7–8 weeks), which fits the
roadmap window Nov 16 → Jan 10. Steps 1 and 2 don't depend on each other and can start right away.

### Step 0 — Prep (½ day)
- `git init` in `dimploma/`, create a private GitHub repo, push the docs.
- Add `.gitignore`, `README` "Run locally" section placeholder, GitHub Project board with Steps 1–9 as issues.
- **Owner-only (not code):** get the topic approved by the supervisor. Ask the physics department for their real pendulum lab manual, so Lab 1 matches what students actually do.

### Step 1 — Pendulum model, standalone (3–4 days)
_Goal: correct physics before any web code. Produces thesis figures for 2.5 / 4.3._
- `engine/twinlab_engine/base.py`: `TwinModel` ABC, `SignalSpec`, `Params` (see [03 §5.1](03_architecture.md)).
- `engine/twinlab_engine/solver.py`: fixed-step RK4 on NumPy arrays.
- `engine/twinlab_engine/models/pendulum.py`: `param_schema`, `derivatives`, `outputs` (θ, ω, Ek, Ep, E), `metrics` (period from zero crossings, decay ratio, energy loss), `answers_env` (`T0`, `T_exact`).
- `engine/tests/test_pendulum.py`:
  - small angle (5°): measured period within 0.1 % of `2π√(L/g)`
  - large angle (90°, 150°): within 0.1 % of the elliptic-integral period (`scipy.special.ellipk`)
  - b = 0: energy drift < 0.01 % over 60 s. b > 0: energy decreases monotonically
- `notebooks/01_pendulum_validation.ipynb`: the same checks as plots (θ(t), phase portrait, T vs θ₀ curve, energy).

**Done when:** `pytest engine/` is green and the notebook plots look right.

### Step 2 — Scaffold, Docker, CI (2 days)
```
dimploma/
├── backend/        FastAPI app (app/), alembic/, tests/, pyproject.toml
├── engine/         twinlab_engine package (installed into backend as a path dependency)
├── frontend/       Vite + React + TS + Tailwind
├── seed/           labs/*.yaml, users.yaml
├── notebooks/
├── docs/
└── docker-compose.yml   postgres (timescale/timescaledb-ha:pg16, port 5433) · backend · frontend (dev)
```
- `backend/app/core/`: `config.py` (pydantic-settings, `.env`), `db.py` (SQLAlchemy 2 async + asyncpg), `security.py` (bcrypt/argon2, JWT), `deps.py` (`current_user`, `require_role`).
- `GET /api/health` returns DB status.
- Frontend: Vite + Tailwind + React Router + TanStack Query + i18next (ru, en) + oxlint (same as kz_quiz).
- CI (GitHub Actions): ruff, mypy, pytest (with a Postgres service), `tsc --noEmit`, oxlint, `vite build`.
- `scripts/dev.sh` (like kz_quiz): starts DB, applies migrations, seeds, runs backend + frontend.

**Done when:** `./scripts/dev.sh` serves the frontend at :5173 and it shows "API ok" from `/api/health`. CI is green.

### Step 3 — Database + seed (2–3 days)
MVP subset of [04_erd.md](04_erd.md), one Alembic migration (plus the extension/hypertable SQL):

| Group | Tables |
|-------|--------|
| Identity | `users`, `groups`, `group_members` |
| Content | `courses`, `modules`, `twin_models`, `labs`, `lab_tasks` |
| Assignment | `assignments`, `lab_variants`, `lab_sessions` |
| Runs | `twin_runs`, `telemetry` (hypertable), `control_events` |
| Assessment | `submissions`, `submission_answers` |

Skills, devices, AI and mastery tables come later. `lab_tasks.skill_id` stays nullable until then.

Seed command: `uv run python -m app.seed` in `backend/` (code in `app/seed/`, data in
`backend/seed_data/`). Idempotent, `--reset` refused in production, like kz_quiz:
1. Upserts `twin_models` from the engine registry (`param_schema`, signals and defaults come straight from the Python class, so there is one source of truth).
2. Creates 1 teacher, 1 admin, 1 group with 3 students, from `seed_data/demo.yaml`. They share one
   password, `SEED_PASSWORD`; if unset, it's generated into `backend/.env.seed` (gitignored).
3. Loads `seed_data/labs/pendulum_period.yaml` → course "Physics I", module "Oscillations", lab + tasks.
   Every `answer_expr` is evaluated at the base parameters and at each variant rule's extremes,
   so a broken formula fails at seed time, not during grading.
4. Creates one open assignment for the group (due in 30 days).

Example lab file:
```yaml
course: {code: PHY101, title: "Physics I"}
module: "Oscillations"
lab:
  title: "Lab 1. Period of a pendulum"
  twin: pendulum
  objectives_md: |
    - Measure the period of a pendulum and compare it with T₀ = 2π√(L/g)
    - See where the small-angle formula stops working
  instructions_md: |
    1. Run the pendulum with your initial angle and measure the period.
    2. ...
  variant_rules:
    L:      {min: 0.5, max: 1.5, step: 0.1}
    theta0: {choices: [5, 8, 10]}
    locked: [L, g]
  tasks:
    - type: numeric
      prompt_md: "Measured period T for your L and θ₀, seconds"
      answer_expr: "T_exact"
      tolerance_pct: 2
      points: 3
    - type: numeric
      prompt_md: "Theoretical period T₀ = 2π√(L/g), seconds"
      answer_expr: "2*pi*sqrt(L/g)"
      tolerance_pct: 1
      points: 2
    - type: numeric
      prompt_md: "Set θ₀ = 90°. By what percent is T larger than T₀?"
      answer_expr: "100*(T_exact_at(90)/T0 - 1)"
      tolerance_pct: 5
      points: 3
    - type: choice
      prompt_md: "How does the period change if the mass is doubled?"
      choices: ["Increases", "Decreases", "Does not change"]
      correct_choice: 2
      points: 2
```
(`T_exact_at(θ)` is a helper exposed by `answers_env`.)

**Done when:** `seed.py` runs twice without errors, and the rows are visible in `psql`.

### Step 4 — Auth + core REST (3 days)
Subset of [08_backend_api.md](08_backend_api.md):

| Endpoint | Notes |
|----------|-------|
| `POST /api/auth/login`, `POST /api/auth/refresh`, `POST /api/auth/logout`, `GET /api/me` | JWT in memory on the client, refresh in httpOnly cookie |
| `GET /api/assignments` | Role-scoped: students get their groups' assignments + progress |
| `GET /api/assignments/{id}` | Lab objectives, tasks (prompts only), my attempts |
| `POST /api/assignments/{id}/sessions` | Creates/resumes session. Creates the **variant** on first call: deterministic `seed = hash(assignment_id, student_id)` |
| `GET /api/sessions/{id}` | Session, variant params, twin schema, runs, draft answers |
| `PUT /api/sessions/{id}/draft` | Save answer drafts (JSONB on the session) |
| `GET /api/runs/{id}/telemetry`, `GET /api/runs/{id}/telemetry.csv` | Downsampled series / full CSV |
| `GET /api/assignments/{id}/submissions` | Teacher: table of submissions |

`app/labs/variants.py`: generate params from `variant_rules` (ranges with steps, choices), merged over the twin defaults. Unit-tested for determinism and range limits.

**Done when:** pytest covers login, role checks (student can't read another student's session), and variant determinism.

### Step 5 — Engine in the API + WebSocket (4–5 days)
- `engine/twinlab_engine/runner.py`: `RunLoop`, an asyncio task per run with drift-corrected pacing, applying pending controls each frame, calling `on_frame(frame)` and `on_stop(metrics)`.
- `backend/app/twins/engine_client.py`: `EngineClient` interface + `InProcessEngine` implementation (dict of `run_id → RunLoop`). **This is the seam where Redis goes later.**
- `backend/app/twins/recorder.py`: buffers frames, bulk-inserts into `telemetry` every 1 s (`COPY` via asyncpg).
- `backend/app/sessions/ws.py`: `/ws/sessions/{id}`, token sent in a first `auth` message
  (not `?token=`, which would end up in access logs). MVP message subset:
  - client: `run.start`, `run.pause`, `run.resume`, `run.reset`, `run.stop`, `control.set`, `ping`
  - server: `hello`, `run.started`, `frames`, `run.summary`, `ack`, `error`, `pong`
- Validation of `control.set` against `param_schema` (range, `x-live`, locked-by-variant) → `control_events` row.
- On WS disconnect: pause, stop after 60 s.
- `scripts/ws_client.py`: a tiny CLI that logs in, starts a run, changes damping, and prints frames. It lets you test the backend before the UI exists.

**Done when:** the CLI shows ~30 frames/s, the period in `run.summary` matches the engine test, and telemetry rows are in the DB.

### Step 6 — Frontend shell (3 days)
- Login page, auth store, protected routes by role, API client generated from OpenAPI.
- App layout (top bar, language switch RU/EN, user menu).
- Student **Dashboard**: assigned labs with status and deadline.
- **Lab intro** page: objectives, my variant summary, [Start] → creates session → `/workspace/:sessionId`.
- Teacher **Submissions** page: table (student, submitted at, score, late).

**Done when:** a student and a teacher can each log in and see their pages with seeded data.

### Step 7 — Lab Workspace (8–10 days) ★ the biggest step
Layout and components from [07 §4.1, §5](07_frontend.md):
1. `realtime/wsClient.ts`: connect, reconnect with backoff, typed messages, `req`/`ack`.
2. `stores/liveStore.ts`: ring buffers (`Float64Array`/`Float32Array`) per signal, written outside React.
3. `features/workspace/LiveChart.tsx`: uPlot reading the ring buffer every 2nd animation frame, signal toggles, pause.
4. `features/workspace/SchemaForm.tsx`: sliders/selects from `param_schema`, `x-group` sections, locked params, `x-live` enabled while running, throttle 10 msg/s.
5. `twins/pendulum/Scene.tsx`: pivot, rod, bob, trail. `useFrame` interpolates θ between the two latest frames (~70 ms render delay). Energy bar overlay.
6. `RunControls`, `MetricsPanel` (live + summary).
7. `TaskPanel`: task list, Markdown + KaTeX, numeric/choice inputs with debounced draft save.
8. 2D SVG fallback if WebGL is unavailable (can be very simple in the MVP).

**Done when:** the pendulum swings smoothly at 60 fps, the chart scrolls live, damping changes take effect while running, changing L needs a reset, and the metrics show the period.

### Step 8 — Submission + auto-grading + results (3–4 days)
- `app/assessment/grading.py`:
  - build `env = variant params ∪ model.answers_env(params)`
  - `numeric`: evaluate `answer_expr` in `env` (safe AST evaluator), then correct if `|a − e| ≤ tol% · |e|`
  - `choice`: exact match
  - score = sum of points. Store `expected` next to the answer (for the teacher and the thesis)
- `POST /api/sessions/{id}/submission` → instant per-task result. Session status `submitted`. Late flag.
- Student **Results** page: per task, your answer vs. correct/incorrect (the expected value is shown after the due date only, so students can't share answers).
- Teacher: click a submission row to see answers vs. expected.
- Unit tests: tolerance edges, missing answers, expressions that use `answers_env` helpers.

**Done when:** the full student flow works end to end and the teacher sees the score.

### Step 9 — Hardening + demo (3 days)
- Playwright E2E: student happy path (login → run → change param → submit → results) and teacher table.
- `docker compose up` on a clean machine + `seed.py` works following the README alone.
- Basic load check: 20 concurrent runs via `scripts/ws_client.py --n 20`, record CPU and frame timing (first numbers for Chapter 4).
- Optional: deploy to a VPS with Caddy (reuse the kz_quiz `deploy/` setup).
- Record a 2-minute demo video and show it to the supervisor at **M3**.

**Status (done):** Playwright E2E (`frontend/e2e/`, `npm run e2e`, also in CI) covers the
student path and the teacher table on a throwaway database. The Docker stack was built from
scratch in a separate compose project (`-p`, own volumes and ports) and passed the same E2E
tests. Load check: 20 and 50 concurrent runs hold 30 frames/s ([11_load_check.md](11_load_check.md));
it found a memory spike on mass login (parallel argon2), now capped. `npm run e2e:demo`
records the flow as video, the base for the M3 demo. The VPS deploy is still optional.

### Step 10 — AI tutor v1 (first step after the MVP)
_Goal: the tutor from [06 §2](06_ai_modules.md), working in the Lab 1 workspace, measurable for Chapter 4._
- `app/llm/`: one adapter. `OpenAILLM` (Responses API, streaming, server-side tool loop chained with
  `previous_response_id`, `prompt_cache_key`, hashed `safety_identifier`, token logging, refusal and
  error handling) and `FakeLLM` (scripted for tests; demo answers when no key is set).
  `LLM_PROVIDER=auto` uses OpenAI only when `OPENAI_API_KEY` is set. Tests and E2E always use the fake.
- `app/tutor/`: lab context (task prompts, never answers; parameter schema; the variant), a live twin
  snapshot per question (from the `SessionHub`: run status, t, values; last finished run's metrics;
  recent actions), sent as `developer` messages so student text can't pose as server data.
- Tools: `get_run_metrics`, `propose_parameters` (validated against the schema and the locked list;
  the student applies it with one click, logged as `via: "tutor"`).
- Answer-leak guard (hints mode, before the due date): numbers within tolerance of the student's own
  expected values are masked while streaming (`•••`) and the answer is flagged for the teacher.
  Deviation from 06 §2.5: masking instead of regenerating, so the answer can stream.
- Limits and logging: 30 questions per student per hour; every answer stores model, tokens (incl.
  cached), tool calls, the twin snapshot, the flag and the student's 👍/👎 (migration `0003`).
- Frontend: tutor drawer in the workspace (context line, streamed Markdown + LaTeX, proposal cards,
  rating, hints and demo badges, remembers open state); the teacher reads the transcript on the
  submission page.
- **Later:** RAG over course materials (done in Step 11), `highlight_chart`, tutor-topic
  analytics, Redis-based limits.

**Status (done):** backend, frontend and an E2E test (with the demo model), then checked with the
real `gpt-5-mini`: answers stream in ~4–8 s, use the live snapshot (run going, b = 0 → no damping),
call `propose_parameters` (card "m: 1 → 2", applied after Reset), refuse to give or confirm a task's
number in hints mode, and answer short messages in the course language. About 1.5–4k input and
300–500 output tokens per question; a tool round reuses ~2k cached tokens.

### Step 11 — Course materials for the tutor (RAG + citations)
_Goal: the tutor answers from the teacher's own lecture notes and shows where it read it ([06 §3](06_ai_modules.md))._
- Teacher page **Материалы**: upload PDF / DOCX / Markdown / text (≤ 20 MB) per course, see the
  processing status, open, reindex, delete. Students see the ready ones on the lab page.
- Ingestion as a background job in the API process (`app/core/jobs.py`; the ai-worker + Redis queue
  comes later): extract text with page numbers (pypdf, python-docx), drop running headers / page
  numbers / hyphenation, chunk ~500 tokens with ~80 overlap (characters ÷ 4, a new heading starts a
  new chunk), embed, store in `document_chunks` (pgvector HNSW + `tsvector` 'simple', migration `0004`).
  Unfinished uploads are picked up again after a restart.
- Embeddings behind the adapter: OpenAI `text-embedding-3-small` shortened to 1024 dimensions when a
  key is set, otherwise an offline hashing embedder (words + character trigrams). Vector search only
  compares chunks embedded with the current model; the page offers "Reindex" when that changed.
- Hybrid retrieval: vector + keyword (ORed words, crude prefix stemming) fused with RRF.
- Tutor: the top 6 excerpts go with each question as a numbered `<materials>` developer message,
  `search_course_materials` finds more; the model cites `[n]`; cited sources stream as `citation`
  events and are stored (cited + everything retrieved, for retrieval hit@k). The leak guard skips
  `[n]` markers. Sources open in an in-app viewer tab (PDF at the page; Markdown rendered).
- Deviations from 06 §3: pypdf instead of PyMuPDF (AGPL), OpenAI / hashing embeddings instead of a
  local bge-m3 server (no 2 GB model to run), in-process jobs instead of the ai-worker.

**Status (done):** 249 backend, 84 frontend and 5 E2E tests. Checked with the real models: a lecture
note (3 sections) indexed with OpenAI embeddings; "why doesn't the period depend on mass?" cited the
"Математический маятник" section, "what about large angles?" quoted "Большие амплитуды" [1].

## 5. MVP acceptance checklist (the demo script)

- [x] `./scripts/dev.sh` (or `docker compose up` + seed) gives a working system from scratch
- [x] Student logs in (RU or EN) and sees "Lab 1. Period of a pendulum" with a deadline
- [x] Two students get **different** L / θ₀ values
- [x] Run: the 3D pendulum swings smoothly, the θ/ω chart updates live
- [x] Damping changes live. L is locked by the variant
- [x] Stop: the measured period appears in the metrics
- [x] Answers auto-save. After a page reload the drafts are still there
- [x] Submit: per-task correct/incorrect + total score, checked against **that student's** variant
- [x] Teacher sees the submissions table and opens one submission
- [x] Telemetry of a run downloads as CSV
- [ ] CI green (all checks pass locally; confirm the new E2E job in GitHub Actions). Engine and grading tests pass

## 6. Order of work (suggested calendar)

| Week | Work |
|------|------|
| 1 | Step 0, Step 1 (physics + notebook), start Step 2 |
| 2 | Step 2 done, Step 3 |
| 3 | Step 4, start Step 5 |
| 4 | Step 5 done (backend complete, tested with the CLI) |
| 5 | Step 6, start Step 7 |
| 6–7 | Step 7 (workspace) |
| 8 | Step 8, Step 9 → **M3 demo** |

Thesis work in parallel: Chapter 1 literature review (weeks 1–4), Chapter 2 design sections from these docs (weeks 3–8).

## 7. After the MVP (what plugs in where)

| Next feature | Plugs into |
|--------------|------------|
| AI tutor | New `tutor/` module. Reads twin state from `EngineClient`. Drawer in the workspace |
| DC motor twin | New engine model + `twins/dcMotor/Scene.tsx` + YAML lab. **No core changes** |
| Separate engine process + Redis | Replace `InProcessEngine` with `RedisEngineClient` |
| Real-data mode (no hardware) | Measurement import (CSV, phyphox) as telemetry `source = device`, calibration job, residual chart; rename the `hardware` enum values to `real_data` |
| Lab editor + AI drafts | UI writes the same `labs` / `lab_tasks` rows the YAML seed writes |

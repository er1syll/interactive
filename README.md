# TwinLab — Interactive Digital Twin Laboratory

**Diploma topic (RU):** Проектирование лаборатории интерактивных цифровых двойников для изучения университетских курсов на основе технологий ИИ и ЦД

**Diploma topic (EN):** Design of an interactive digital-twin laboratory for studying university courses based on AI and digital-twin technologies

**Working name:** TwinLab

---

## Аннотация (short abstract, RU)

Разрабатывается веб-платформа «TwinLab»: виртуальная лаборатория, в которой
студенты выполняют лабораторные работы университетских курсов (физика, теория
автоматического управления, теплотехника) на интерактивных цифровых двойниках
физических объектов. Двойник — это математическая модель объекта в реальном
времени с 3D-визуализацией, графиками и управлением. Двойники сопоставляются с
реальными измерениями: студент загружает данные эксперимента (например, записанные
смартфоном в приложении phyphox или на лабораторной установке), система подбирает
параметры двойника и сравнивает кривые. Модули ИИ: ИИ-тьютор (LLM + RAG по материалам курса, видит состояние
двойника), генерация вариантов и автопроверка лабораторных работ, адаптивная
траектория обучения (Bayesian Knowledge Tracing), калибровка двойника и
обнаружение расхождений по реальным измерениям.

## The idea in one paragraph

A university lab costs money, has limited seats, and is open only a few hours a week.
TwinLab gives every student a **digital twin** of the lab bench in the browser: a live
simulation of the real object (pendulum, DC motor with PID, thermal chamber), drawn in 3D,
with real-time charts and controls. The twins are checked against **real measurements**: a
student records a real pendulum with a phone (phyphox) or brings data from the physical lab,
uploads it, and TwinLab fits the twin's parameters to the data and overlays both curves. That
physical → virtual data link makes it more than a simulation (a digital shadow in Kritzinger's
terms), with no custom hardware to build. On top of that sits an **AI layer**: a tutor that knows the course materials
*and* what is happening in the student's twin right now, AI-assisted lab authoring and
grading for teachers, and learning analytics that pick each student's next step.

## How it works (one lab, end to end)

1. **Teacher** uploads lecture PDFs / lab manuals → they are chunked and embedded for the AI tutor.
2. Teacher creates a lab: picks a twin (e.g. *DC motor + PID*), writes or **AI-generates**
   the objectives and tasks, sets parameter ranges → every student gets a **unique variant**.
3. Teacher assigns the lab to a group with a deadline.
4. **Student** opens the Lab Workspace: 3D twin in the center, controls on the right, live
   charts below, tasks on the left, AI tutor in a side drawer.
5. Student changes parameters and runs experiments. The simulation runs on the server and
   streams state over WebSocket at 20–30 Hz. Every action is logged.
6. Student is stuck → asks the **AI tutor**. The tutor sees the lab, the current twin state
   (e.g. "overshoot 34 %, Kp = 12") and course materials. It answers with hints, not the
   final answer, and can *propose* parameter changes that the student applies with one click.
7. Student submits answers. Numeric answers are **checked automatically** against values the
   twin model computes for the student's own variant. The written conclusion gets
   **AI rubric feedback**, and the teacher confirms the grade.
8. **Skill mastery** (BKT) is updated → dashboard recommends what to do next.
9. Teacher sees group analytics: mastery heatmap, common mistakes, what students ask the tutor.
10. In **real-data mode** the student uploads measurements of the real object (phone sensors
    via phyphox, or the physical lab). The twin is fitted to them (**calibration**), and the gap
    between measured and simulated values is shown and flagged (**anomaly detection**).

## Documents

| # | File | What it covers |
|---|------|----------------|
| 1 | [docs/01_pm.md](docs/01_pm.md) | Project management: charter, scope, roadmap (Gantt), WBS, backlog, risks |
| 2 | [docs/02_requirements.md](docs/02_requirements.md) | Actors, use cases, functional and non-functional requirements |
| 3 | [docs/03_architecture.md](docs/03_architecture.md) | System architecture, components, data flows, sequence diagrams, deployment |
| 4 | [docs/04_erd.md](docs/04_erd.md) | ERD (Mermaid) and full table definitions |
| 5 | [docs/05_digital_twins.md](docs/05_digital_twins.md) | Twin catalog: math models, parameters, scenarios, comparison with real measurements |
| 6 | [docs/06_ai_modules.md](docs/06_ai_modules.md) | AI tutor (RAG + tools), lab generation, grading, BKT, calibration, anomalies |
| 7 | [docs/07_frontend.md](docs/07_frontend.md) | Screens, routes, wireframes, component tree, real-time rendering |
| 8 | [docs/08_backend_api.md](docs/08_backend_api.md) | REST endpoints, WebSocket protocol, tutor stream |
| 9 | [docs/09_thesis_structure.md](docs/09_thesis_structure.md) | Thesis chapter outline, novelty, experiment and evaluation plan |
| 10 | [docs/10_mvp_plan.md](docs/10_mvp_plan.md) | Step-by-step plan to the MVP (M3): scope, shortcuts, 9 steps, acceptance checklist |
| 11 | [docs/11_load_check.md](docs/11_load_check.md) | Load check: 20 and 50 concurrent live runs, frame timing, CPU and memory |

Read order for a first pass: README → 01 → 02 → 03 → 05. Then 04/07/08 when building.

## Repository layout

| Folder | What |
|--------|------|
| `docs/` | Design documents (this table above) |
| `engine/` | `twinlab_engine` Python package: twin models, RK4 solver, offline simulation, tests |
| `backend/` | FastAPI app (`app/`), Alembic migrations, seed data (`seed_data/`), tests |
| `frontend/` | React + Vite + TypeScript + Tailwind SPA |
| `notebooks/` | Model validation notebooks; `figures/` holds PNGs for the thesis |
| `scripts/` | `dev.sh` local launcher, `ws_client.py` (a live run from the terminal), `e2e_server.py` (API on a throwaway database for E2E tests), `load_test.py` |
| `docker-compose.yml` | PostgreSQL 16 + TimescaleDB + pgvector (and an optional all-in-Docker stack) |

## Run locally

Current state: **MVP done (Steps 0–9) + Step 10, the AI tutor + Step 11, course materials**: the
full student and teacher flow, covered by end-to-end browser tests and a load check, plus an AI
tutor in the workspace that sees the live twin, gives hints (not answers), proposes experiments,
and answers from the teacher's uploaded lecture notes with clickable sources. A student opens Lab 1 and runs
the pendulum on the server: 3D view (60 fps, with a 2D fallback), a scrolling live chart,
controls generated from the parameter schema (damping changes live, other values on Reset),
start/pause/resume/stop/reset, run results with CSV export, and tasks whose answers save as
you type. **Submit** grades the answers at once against the student's own variant; the
results page shows the score and each task (correct values after the due date), and the
teacher opens any submission from the group table. Underneath: login, dashboards, the
WebSocket stream, the core API and the seed data.
See the [MVP plan](docs/10_mvp_plan.md) for what comes next.

Needs [Docker](https://www.docker.com/products/docker-desktop/), [uv](https://docs.astral.sh/uv/) and Node.js 24 (npm).

**Start everything** (database in Docker on port 5433, then backend :8000 and frontend :5173):
```bash
./scripts/dev.sh
```
Open http://localhost:5173 and sign in with a demo account (below). API health:
http://localhost:5173/status, API docs: http://localhost:8000/api/docs.
Ctrl+C stops the apps. The database keeps running; stop it with `docker compose stop db`.

The database uses port **5433** so it doesn't clash with a locally installed PostgreSQL on 5432.

**Or run all of it in Docker** (no local Python/Node needed):
```bash
docker compose --profile app up --build
```
For Docker mode, put `SEED_PASSWORD=<something 8+ chars>` in a root `.env` file first, so you know
the demo password. Ports already taken? Move them: `DB_PORT=5543 API_PORT=8100 WEB_PORT=5273`
(add `-p <name>` to run a second, separate stack with its own database volume).

**Demo data.** `dev.sh` runs the seed on every start; it is idempotent, so a second run changes
nothing. It loads the pendulum twin, Lab 1 from `backend/seed_data/labs/`, and the demo people from
`backend/seed_data/demo.yaml`:

| Email | Role |
|-------|------|
| `teacher@example.com` | teacher |
| `admin@example.com` | admin |
| `student1@example.com` … `student3@example.com` | students in group VT-22-1, Lab 1 assigned |

All demo users share one password: `SEED_PASSWORD`. If you don't set it, the first seed generates
one and saves it in `backend/.env.seed` (gitignored, readable only by you).

```bash
cd backend && uv run python -m app.seed --help
```
```bash
cd backend && uv run python -m app.seed --reset
```
`--reset` wipes all data and seeds again (refused in production).

**Tests and checks** (the backend tests need the database running):
```bash
cd engine && uv sync && uv run pytest && uv run ruff check . && uv run mypy
```
```bash
cd backend && uv sync && uv run pytest && uv run ruff check . && uv run mypy
```
```bash
cd frontend && npm ci && npm run lint && npm run typecheck && npm test && npm run build
```
**End-to-end tests** (Playwright, real browser + real backend). They start their own API on a
throwaway database (`twinlab_e2e_pw`, reset on every run) and a Vite server, so the development
data is never touched. First time only: `npx playwright install chromium`.
```bash
cd frontend && npm run e2e
```
The same tests can check a stack that is already running, e.g. the Docker one:
```bash
cd frontend && E2E_BASE_URL=http://localhost:5173 E2E_PASSWORD=<its SEED_PASSWORD> npm run e2e
```
`npm run e2e:demo` runs them slowly and records a video of each test in `frontend/test-results/`
(the demo recording).

CI runs the same checks, including the E2E tests, on every push (`.github/workflows/ci.yml`).

**Load check**: N students running the twin at once; see [docs/11_load_check.md](docs/11_load_check.md)
for the commands and the numbers (20 and 50 concurrent runs hold 30 frames/s).

**AI tutor.** Without a key the tutor runs in demo mode (a free offline stub, marked "демо-режим"
in the drawer). For real answers put your OpenAI key into `backend/.env` (gitignored) and restart:
```bash
echo "OPENAI_API_KEY=<your key>" >> backend/.env
```
**Course materials.** Teachers upload lecture notes or lab manuals (PDF, DOCX, Markdown, text) on
the **Материалы** page; the tutor then searches them for every question and cites them as [1], [2].
With an OpenAI key the materials are embedded with `text-embedding-3-small`; without one an offline
embedder is used (switching later: press "Переиндексировать"). Files live in `backend/storage/`
(a Docker volume in containers).

Only `backend/.env` holds the key: `backend/.env.example` is committed, so never put it there.
Optional: `OPENAI_MODEL` (default `gpt-5-mini`), `TUTOR_MESSAGES_PER_HOUR` (default 30); see
`backend/.env.example`. Tests and E2E runs never call OpenAI. With `gpt-5-mini` one question
costs about 1.5–4k input and 300–500 output tokens (a fraction of a cent).

**Try a live run without a UI** (backend running, e.g. via `dev.sh`):
```bash
cd backend && uv run python ../scripts/ws_client.py --seconds 10 --damping 0.05
```
It prints the frame rate, live values, and the measured vs. exact period at the end.

**After changing the API**, with the backend running, regenerate the frontend types:
```bash
cd frontend && npm run gen:api
```

**Validation notebook** (θ(t), phase portrait, period vs amplitude, energy, damping):
```bash
cd engine && uv sync --group notebook && uv run jupyter lab ../notebooks
```
Set `LANG = "en"` in the first code cell for English figure labels (default is Russian for the thesis).

## Tech stack (summary)

| Layer | Choice |
|-------|--------|
| Frontend | React 19 + TypeScript + Vite, Tailwind CSS, React Router, TanStack Query, Zustand |
| 3D / charts | React Three Fiber + drei (3D twins), uPlot (live telemetry), Recharts (analytics) |
| Backend | FastAPI (Python 3.12), SQLAlchemy 2, Alembic, Pydantic v2 |
| Simulation | NumPy / SciPy (RK4 / `solve_ivp`) in an asyncio twin engine |
| Database | PostgreSQL 16 + **TimescaleDB** (telemetry) + **pgvector** (RAG embeddings) |
| Messaging | Redis (pub/sub + job queue via `arq`), planned for scaling past one process |
| AI | OpenAI Responses API (`gpt-5-mini`) behind a provider adapter (`app/llm/`); local `bge-m3` embeddings (planned); scikit-learn |
| Real data | No custom hardware: CSV import of real measurements (phyphox on a phone, physical-lab data) |
| Infra | Docker Compose, Caddy (HTTPS), GitHub Actions CI |

## Glossary

| Term | Meaning |
|------|---------|
| **Digital Model (DM)** | Virtual model with no automatic data link to a physical object |
| **Digital Shadow (DS)** | One-way automatic link: physical → virtual |
| **Digital Twin (DT)** | Two-way automatic link: physical ⇄ virtual (Kritzinger et al., 2018) |
| **Twin model** | A twin *type* (pendulum, DC motor…) — equations + parameter schema |
| **Twin run** | One execution of a twin with a fixed parameter set (start → stop) |
| **Lab session** | A student's work on one assigned lab; contains one or more runs |
| **Real-data mode** | Measurements of the real object are imported; the twin is fitted to them and compared |
| **RAG** | Retrieval-Augmented Generation: the LLM answers using retrieved course text |
| **BKT** | Bayesian Knowledge Tracing: probabilistic estimate of skill mastery |
| **Telemetry** | Time series of signals (θ, ω, T, …) from the simulation or imported measurements |

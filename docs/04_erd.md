# 04 — Database Design (ERD)

PostgreSQL 16 with two extensions:
- **TimescaleDB**: `telemetry` is a hypertable (time-partitioned, compressed).
- **pgvector**: `document_chunks.embedding vector(1024)` for RAG.

Conventions: `uuid` primary keys (generated with `gen_random_uuid()`), except high-volume
append-only tables, which use `bigint` identity. All timestamps are `timestamptz`. Enums are
Postgres enum types. Flexible, model-specific data (parameters, metrics, rubrics) is `jsonb`
and is validated by Pydantic + the twin's JSON Schema.

## 1. Overview (entities and relations)

```mermaid
erDiagram
    USERS ||--o{ GROUP_MEMBERS : "belongs"
    GROUPS ||--o{ GROUP_MEMBERS : "has"
    USERS ||--o{ COURSES : "owns"
    COURSES ||--o{ COURSE_GROUPS : "offered to"
    GROUPS ||--o{ COURSE_GROUPS : "takes"
    COURSES ||--o{ MODULES : "contains"
    COURSES ||--o{ SKILLS : "defines"
    SKILLS ||--o{ SKILL_PREREQUISITES : "requires"
    MODULES ||--o{ LABS : "contains"
    TWIN_MODELS ||--o{ LABS : "used by"
    LABS ||--o{ LAB_TASKS : "has"
    SKILLS ||--o{ LAB_TASKS : "assessed by"
    LABS ||--o{ ASSIGNMENTS : "assigned as"
    GROUPS ||--o{ ASSIGNMENTS : "receives"
    ASSIGNMENTS ||--o{ LAB_VARIANTS : "generates"
    USERS ||--o{ LAB_VARIANTS : "gets"
    ASSIGNMENTS ||--o{ LAB_SESSIONS : "worked in"
    USERS ||--o{ LAB_SESSIONS : "works"
    LAB_SESSIONS ||--o{ TWIN_RUNS : "contains"
    TWIN_MODELS ||--o{ TWIN_RUNS : "instantiated"
    TWIN_RUNS ||--o{ TELEMETRY : "records"
    TWIN_RUNS ||--o{ CONTROL_EVENTS : "logs"
    TWIN_RUNS ||--o{ ANOMALIES : "flags"
    TWIN_RUNS ||--o| MEASUREMENTS : "imported as"
    MEASUREMENTS ||--o{ CALIBRATIONS : "fitted to"
    LAB_SESSIONS ||--o| SUBMISSIONS : "ends with"
    SUBMISSIONS ||--o{ SUBMISSION_ANSWERS : "contains"
    LAB_TASKS ||--o{ SUBMISSION_ANSWERS : "answered"
    USERS ||--o{ SKILL_MASTERY : "has"
    SKILLS ||--o{ SKILL_MASTERY : "tracked"
    COURSES ||--o{ DOCUMENTS : "materials"
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : "split into"
    USERS ||--o{ TUTOR_CONVERSATIONS : "chats"
    LAB_SESSIONS |o--o{ TUTOR_CONVERSATIONS : "context"
    TUTOR_CONVERSATIONS ||--o{ TUTOR_MESSAGES : "contains"
    USERS ||--o{ AI_GENERATIONS : "requests"
```

28 tables in 5 domains: **Identity & org**, **Courses & labs**, **Twins, runs & real data**,
**Assessment & mastery**, **AI**.

## 2. Domain diagrams with attributes

### 2.1 Identity, courses and labs

```mermaid
erDiagram
    USERS {
        uuid id PK
        string email UK
        string password_hash
        string full_name
        enum role "student|teacher|admin"
        enum locale "ru|kk|en"
        bool is_active
        timestamptz last_login_at
        timestamptz created_at
    }
    GROUPS {
        uuid id PK
        string name UK "e.g. VT-22-1"
        int year
        timestamptz created_at
    }
    GROUP_MEMBERS {
        uuid group_id PK, FK
        uuid user_id PK, FK
        timestamptz joined_at
    }
    COURSES {
        uuid id PK
        string code UK "PHY101"
        string title
        text description
        uuid owner_id FK "nullable"
        enum language "ru|kk|en"
        bool is_published
        timestamptz created_at
    }
    COURSE_GROUPS {
        uuid course_id PK, FK
        uuid group_id PK, FK
        uuid teacher_id FK
        string semester "2026-fall"
    }
    MODULES {
        uuid id PK
        uuid course_id FK
        string title
        int order_index
    }
    SKILLS {
        uuid id PK
        uuid course_id FK
        string code "ctrl.pid.tuning"
        string name
        text description
        float p_init
        float p_learn
        float p_guess
        float p_slip
    }
    SKILL_PREREQUISITES {
        uuid skill_id PK, FK
        uuid requires_skill_id PK, FK
    }
    LABS {
        uuid id PK
        uuid module_id FK
        uuid twin_model_id FK
        string slug "pendulum-period"
        string title
        text objectives_md
        text instructions_md
        enum mode "simulation|real_data|any"
        jsonb variant_rules
        jsonb fixed_params
        int time_limit_min
        bool ai_generated
        enum status "draft|published|archived"
        uuid created_by FK
        timestamptz created_at
    }
    LAB_TASKS {
        uuid id PK
        uuid lab_id FK
        int order_index
        enum type "numeric|choice|text|observation|goal"
        text prompt_md
        string answer_expr "2*pi*sqrt(L/g)"
        jsonb goal_spec "overshoot_pct lt 5"
        float tolerance_pct
        jsonb choices
        int correct_choice
        jsonb rubric
        float points
        uuid skill_id FK
    }
    ASSIGNMENTS {
        uuid id PK
        uuid lab_id FK
        uuid group_id FK
        uuid assigned_by FK
        timestamptz opens_at
        timestamptz due_at
        enum tutor_mode "off|hints|full"
        int max_attempts
    }
    LAB_VARIANTS {
        uuid id PK
        uuid assignment_id FK
        uuid student_id FK
        jsonb params
        int seed
    }

    USERS ||--o{ GROUP_MEMBERS : ""
    GROUPS ||--o{ GROUP_MEMBERS : ""
    USERS ||--o{ COURSES : "owner"
    COURSES ||--o{ COURSE_GROUPS : ""
    GROUPS ||--o{ COURSE_GROUPS : ""
    COURSES ||--o{ MODULES : ""
    COURSES ||--o{ SKILLS : ""
    SKILLS ||--o{ SKILL_PREREQUISITES : ""
    MODULES ||--o{ LABS : ""
    LABS ||--o{ LAB_TASKS : ""
    SKILLS ||--o{ LAB_TASKS : ""
    LABS ||--o{ ASSIGNMENTS : ""
    GROUPS ||--o{ ASSIGNMENTS : ""
    ASSIGNMENTS ||--o{ LAB_VARIANTS : ""
    USERS ||--o{ LAB_VARIANTS : ""
```

### 2.2 Twins, runs and real measurements

No hardware (scope decision of 2026-10-05): the physical side is **imported measurements** of a real
experiment (phone sensors via phyphox, or the physical lab). An import is stored as a run of kind
`measured` whose telemetry has `source = device`, plus a `measurements` row with its metadata, so the
same charts, exports and residual code work for simulated and real data.

```mermaid
erDiagram
    TWIN_MODELS {
        uuid id PK
        string key UK "pendulum"
        string version "1.0"
        string name
        enum domain "physics|control|thermal|electrical"
        text description_md
        jsonb param_schema
        jsonb signal_schema
        jsonb input_schema
        jsonb default_params
        bool supports_real_data "MVP column: supports_hardware"
        string scene_key "frontend 3D scene"
        bool is_active
    }
    MEASUREMENTS {
        uuid id PK
        uuid run_id FK "UK, the measured run"
        uuid session_id FK
        uuid uploaded_by FK
        enum source_kind "phyphox|lab|other"
        string filename
        jsonb mapping "CSV column → signal, unit, scale"
        int samples
        float duration_s
        float sample_rate_hz
        text notes
        timestamptz created_at
    }
    CALIBRATIONS {
        uuid id PK
        uuid measurement_id FK
        jsonb free_params "L, b, theta0"
        jsonb params "fitted values"
        jsonb uncertainty "standard errors"
        float rmse
        float r2
        enum status "done|failed|bounds_hit"
        uuid created_by FK
        timestamptz created_at
    }
    LAB_SESSIONS {
        uuid id PK
        uuid assignment_id FK
        uuid student_id FK
        uuid variant_id FK
        enum mode "simulation|real_data"
        enum status "active|submitted|graded|reviewed|abandoned"
        int attempt_no
        int active_seconds
        jsonb draft_answers
        timestamptz started_at
        timestamptz ended_at
    }
    TWIN_RUNS {
        uuid id PK
        uuid session_id FK "nullable: teacher sandbox"
        uuid twin_model_id FK
        enum kind "live|measured"
        jsonb params
        jsonb initial_state
        jsonb faults
        float speed "1 = real time"
        enum status "running|paused|stopped|failed"
        jsonb metrics
        timestamptz started_at
        timestamptz ended_at
    }
    TELEMETRY {
        timestamptz time PK
        uuid run_id PK, FK
        enum source PK "sim|device (imported measurement)"
        string signal PK "theta, omega, T"
        float value
    }
    CONTROL_EVENTS {
        bigint id PK
        uuid run_id FK
        enum actor_type "student|teacher|tutor|system"
        uuid actor_id "nullable"
        enum kind "start|pause|resume|reset|stop|set_param|set_input|inject_fault"
        jsonb payload
        float sim_time
        timestamptz created_at
    }
    ANOMALIES {
        uuid id PK
        uuid run_id FK
        string signal
        enum method "residual_z|cusum|iforest"
        float score
        enum severity "info|warning|critical"
        timestamptz window_start
        timestamptz window_end
        text description
        uuid acknowledged_by FK "nullable"
    }

    TWIN_RUNS ||--o| MEASUREMENTS : ""
    MEASUREMENTS ||--o{ CALIBRATIONS : ""
    LAB_SESSIONS ||--o{ MEASUREMENTS : ""
    LAB_SESSIONS ||--o{ TWIN_RUNS : ""
    TWIN_MODELS ||--o{ TWIN_RUNS : ""
    TWIN_RUNS ||--o{ TELEMETRY : ""
    TWIN_RUNS ||--o{ CONTROL_EVENTS : ""
    TWIN_RUNS ||--o{ ANOMALIES : ""
```

### 2.3 Assessment and mastery

```mermaid
erDiagram
    SUBMISSIONS {
        uuid id PK
        uuid session_id FK, UK
        uuid student_id FK
        uuid assignment_id FK
        text conclusion_md
        float auto_score
        float ai_score
        float final_score
        jsonb ai_feedback
        text teacher_comment
        bool is_late
        enum status "auto_graded|ai_graded|reviewed|returned"
        uuid reviewed_by FK
        timestamptz submitted_at
        timestamptz reviewed_at
    }
    SUBMISSION_ANSWERS {
        uuid id PK
        uuid submission_id FK
        uuid task_id FK
        jsonb answer
        jsonb expected
        bool is_correct
        float score
        text feedback
    }
    SKILL_MASTERY {
        uuid student_id PK, FK
        uuid skill_id PK, FK
        float p_mastery
        int observations
        timestamptz updated_at
    }
    LAB_SESSIONS ||--o| SUBMISSIONS : ""
    SUBMISSIONS ||--o{ SUBMISSION_ANSWERS : ""
    LAB_TASKS ||--o{ SUBMISSION_ANSWERS : ""
    SKILLS ||--o{ SKILL_MASTERY : ""
    USERS ||--o{ SKILL_MASTERY : ""
```

### 2.4 AI

```mermaid
erDiagram
    DOCUMENTS {
        uuid id PK
        uuid course_id FK
        string title
        string file_path
        string mime
        enum language "ru|kk|en"
        enum status "uploaded|processing|ready|failed"
        int pages
        text error
        uuid uploaded_by FK
        timestamptz created_at
    }
    DOCUMENT_CHUNKS {
        bigint id PK
        uuid document_id FK
        int chunk_index
        int page
        string heading
        text content
        int tokens
        vector embedding "1024 dims"
        tsvector tsv
    }
    TUTOR_CONVERSATIONS {
        uuid id PK
        uuid user_id FK
        uuid course_id FK
        uuid session_id FK "nullable"
        timestamptz created_at
    }
    TUTOR_MESSAGES {
        bigint id PK
        uuid conversation_id FK
        enum role "user|assistant|tool"
        text content
        jsonb citations
        jsonb tool_calls
        jsonb twin_snapshot
        string model
        int input_tokens
        int output_tokens
        int cached_tokens
        bool flagged
        timestamptz created_at
    }
    AI_GENERATIONS {
        uuid id PK
        enum kind "lab_draft|variants|rubric_grade"
        uuid created_by FK
        jsonb input
        jsonb output
        string model
        int input_tokens
        int output_tokens
        bool accepted
        uuid result_lab_id FK "nullable"
        timestamptz created_at
    }
    COURSES ||--o{ DOCUMENTS : ""
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : ""
    TUTOR_CONVERSATIONS ||--o{ TUTOR_MESSAGES : ""
    LAB_SESSIONS |o--o{ TUTOR_CONVERSATIONS : ""
    USERS ||--o{ TUTOR_CONVERSATIONS : ""
    USERS ||--o{ AI_GENERATIONS : ""
```

## 3. Table notes

### Identity & org
| Table | Purpose | Key constraints / indexes |
|-------|---------|---------------------------|
| `users` | All accounts | `email` unique (lower-cased); index on `role` |
| `groups` | Academic groups | `name` unique |
| `group_members` | User ↔ group (M:N) | PK (`group_id`, `user_id`) |

### Courses & labs
| Table | Purpose | Key constraints / indexes |
|-------|---------|---------------------------|
| `courses` | A university course | `code` unique |
| `course_groups` | Which group takes the course, with which teacher | PK (`course_id`, `group_id`) |
| `modules` | Ordered sections of a course | unique (`course_id`, `order_index`) |
| `skills` | Knowledge components + BKT params (defaults 0.2 / 0.15 / 0.2 / 0.1) | unique (`course_id`, `code`) |
| `skill_prerequisites` | Skill graph (DAG, cycle check in app) | PK (`skill_id`, `requires_skill_id`) |
| `labs` | Lab template on a twin model | unique (`module_id`, `slug`); index (`module_id`), (`twin_model_id`) |
| `lab_tasks` | Ordered tasks of a lab | unique (`lab_id`, `order_index`); checks: numeric → `answer_expr`, choice → `choices` + `correct_choice`, goal → `goal_spec` |
| `assignments` | Lab given to a group with dates | index (`group_id`, `due_at`) |
| `lab_variants` | Per-student parameters | unique (`assignment_id`, `student_id`) |

### Twins, runs & real data
| Table | Purpose | Key constraints / indexes |
|-------|---------|---------------------------|
| `twin_models` | Twin catalog (mirrors engine classes) | unique (`key`, `version`) |
| `measurements` | Imported real measurements (metadata; samples live in `telemetry`) | unique (`run_id`), index (`session_id`) |
| `calibrations` | Twin parameters fitted to a measurement | index (`measurement_id`, `created_at desc`) |
| `lab_sessions` | Student's work on an assignment (one per attempt) | unique (`assignment_id`, `student_id`, `attempt_no`) |
| `twin_runs` | One simulated run, or one imported measurement (`kind = measured`) | index (`session_id`) |
| `telemetry` | **Hypertable** of signal samples | PK (`run_id`, `signal`, `source`, `time`); chunk 1 day; compression after 7 days, `segmentby run_id, signal` |
| `control_events` | Every control action: audit, replay, analytics | index (`run_id`, `created_at`) |
| `anomalies` | Detected deviations | index (`run_id`), (`severity`) |

### Assessment & mastery
| Table | Purpose | Key constraints / indexes |
|-------|---------|---------------------------|
| `submissions` | Final answers of a session | `session_id` unique; index (`assignment_id`, `status`) |
| `submission_answers` | Per-task answer + check result | unique (`submission_id`, `task_id`) |
| `skill_mastery` | BKT state per student per skill | PK (`student_id`, `skill_id`) |

### AI
| Table | Purpose | Key constraints / indexes |
|-------|---------|---------------------------|
| `documents` | Uploaded course materials | index (`course_id`, `status`) |
| `document_chunks` | RAG chunks | **HNSW** index on `embedding vector_cosine_ops`; **GIN** on `tsv`; index (`document_id`) |
| `tutor_conversations` | Chat threads | index (`user_id`), (`session_id`) |
| `tutor_messages` | Messages + citations + token usage | index (`conversation_id`, `id`) |
| `ai_generations` | Log of AI authoring/grading calls (for evaluation: acceptance rate, cost) | index (`kind`, `created_at`) |

## 4. JSONB shapes

**`twin_models.param_schema`** (JSON Schema subset, drives the UI sliders and server validation):
```json
{
  "type": "object",
  "properties": {
    "L":  {"type": "number", "title": "Length",  "unit": "m",     "minimum": 0.1, "maximum": 2.0, "step": 0.01, "default": 1.0},
    "b":  {"type": "number", "title": "Damping", "unit": "N·m·s", "minimum": 0,   "maximum": 0.5, "step": 0.005, "default": 0.02},
    "g":  {"type": "number", "title": "Gravity", "unit": "m/s²",  "enum": [1.62, 3.71, 9.81, 24.79], "default": 9.81}
  },
  "required": ["L", "b", "g"],
  "x-live": ["b"],
  "x-group": {"Geometry": ["L"], "Environment": ["g", "b"]}
}
```
`x-live` = can change while running. Other parameters need a reset.

**`labs.variant_rules`**: what changes per student:
```json
{
  "L":      {"min": 0.4, "max": 1.6, "step": 0.1},
  "theta0": {"choices": [5, 10, 15]},
  "locked": ["L", "g"]
}
```

**`lab_tasks.rubric`** (for `text` tasks):
```json
{
  "criteria": [
    {"id": "c1", "text": "States how period depends on length, with measured values", "max": 2},
    {"id": "c2", "text": "Explains deviation from small-angle formula at large amplitude", "max": 2},
    {"id": "c3", "text": "Mentions sources of error", "max": 1}
  ]
}
```

**`lab_tasks.goal_spec`** (for `goal` tasks, checked against `twin_runs.metrics`):
```json
{"overshoot_pct": {"lt": 5}, "settling_s": {"lt": 2.0}, "ess_pct": {"lt": 1}}
```

**`twin_runs.metrics`** (computed by the model's `metrics()` at stop):
```json
{"period_s": 2.007, "amplitude_decay_ratio": 0.93, "energy_loss_pct": 14.2}
```

**`submissions.ai_feedback`**:
```json
{"criteria": [{"id": "c1", "score": 2, "comment": "…"}], "summary": "…", "model": "gpt-5-mini"}
```

## 5. Data volume estimate (pilot)

| Item | Estimate |
|------|----------|
| Students | 60–100 |
| Runs per student per lab | ~5–10, ~2 min each |
| Telemetry | 20 frames/s × 4–6 signals × 120 s ≈ 12k rows per run → ~10–15 M rows for the pilot |
| Storage | < 1 GB raw, much less after Timescale compression (typically 10–20×) |
| Chunks | ~10 documents × 100 pages → ~3–5k chunks × 1024 floats ≈ 20 MB |

## 6. Migrations

**Implemented so far** (MVP Step 3): migration `0001` enables the extensions, `0002` creates the 16
MVP tables (no `skills`, `measurements`, `calibrations`, `anomalies`, `skill_mastery`, AI tables yet,
and no `skill_id` column until that table exists). The MVP schema still uses the names `hardware`
(lab / session mode enums), `device_cmd` and `twin_models.supports_hardware`; they are renamed for
real-data mode when that feature is built. CI runs `alembic check` so the models
and migrations can't drift apart. `0003` (Step 10) adds `tutor_conversations` (one per lab session,
`session_id` unique) and `tutor_messages`, with an extra `rating smallint` (−1 / 1) for the
students' thumbs, used in the tutor evaluation. `0004` (Step 11) adds `documents` (plus `filename`,
`size_bytes`, `chunks`, `embedding_model`, the model that indexed it) and `document_chunks` with
`embedding vector(1024)` (HNSW, cosine) and a generated `tsv` column (`to_tsvector('simple', …)`, GIN).

Alembic, one migration per feature. The first migration enables the extensions:
```sql
CREATE EXTENSION IF NOT EXISTS timescaledb;
CREATE EXTENSION IF NOT EXISTS vector;
-- after creating telemetry:
SELECT create_hypertable('telemetry', 'time', chunk_time_interval => interval '1 day');
ALTER TABLE telemetry SET (timescaledb.compress, timescaledb.compress_segmentby = 'run_id, signal');
SELECT add_compression_policy('telemetry', interval '7 days');
CREATE INDEX ON document_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX ON document_chunks USING gin (tsv);
```

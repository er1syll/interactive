# 03 — Architecture & How It Works

## 1. Architectural style

**Modular monolith + specialized workers.** One FastAPI application owns the domain
(users, courses, labs, assessment, AI tutor API). Work that is long-running or real-time
goes to separate processes that talk through Redis:

- **twin-engine**: runs the simulations in real time.
- **mqtt-bridge**: connects physical devices.
- **ai-worker**: document ingestion, grading, analytics jobs.

Why not microservices: 1–2 developers, one database, one deploy. The worker split gives the
two things that matter here (real-time isolation and horizontal scaling of the engine)
without the cost of a service mesh.

## 2. Digital-twin layered model

TwinLab follows the classic 5-layer DT reference model (similar to ISO 23247 for
manufacturing twins, simplified for education):

```mermaid
flowchart BT
    L1["<b>1. Physical layer</b><br/>ESP32 thermal bench: DS18B20 sensor, PTC heater, fan"]
    L2["<b>2. Connectivity layer</b><br/>MQTT (Mosquitto) · WebSocket · REST"]
    L3["<b>3. Data layer</b><br/>PostgreSQL + TimescaleDB (telemetry) · pgvector (materials) · Redis (live state)"]
    L4["<b>4. Model layer</b><br/>Twin engine: ODE models, RK4 solver, calibration, residual monitoring"]
    L5["<b>5. Service / application layer</b><br/>Lab workspace · AI tutor · grading · BKT · analytics · teacher tools"]
    L1 --> L2 --> L3 --> L4 --> L5
    L5 -. commands / setpoints .-> L2 -. MQTT cmd .-> L1
```

| Twin | Physical counterpart | Data link | Level (Kritzinger) |
|------|----------------------|-----------|--------------------|
| Pendulum | none | — | Digital Model |
| DC motor + PID | none (designed for an optional encoder bench) | — | Digital Model |
| Thermal chamber | ESP32 bench | device ⇄ twin | **Digital Twin** |

## 3. Component diagram

```mermaid
flowchart LR
    subgraph Client["Browser (React SPA)"]
        UI[Pages & components]
        R3F[3D scene - React Three Fiber]
        CH[Live charts - uPlot]
        WSC[WebSocket client]
        SSE[Tutor stream client]
    end

    subgraph Edge
        CAD[Caddy<br/>HTTPS, static files, reverse proxy]
    end

    subgraph Backend
        API[FastAPI app<br/>REST · WS gateway · SSE]
        ENG[twin-engine<br/>asyncio workers]
        AIW[ai-worker<br/>arq jobs]
        BR[mqtt-bridge]
        EMB[embeddings service<br/>bge-m3 / TEI]
    end

    subgraph Data
        PG[(PostgreSQL 16<br/>+ TimescaleDB<br/>+ pgvector)]
        RD[(Redis<br/>pub/sub · queues · cache)]
        FS[(File storage<br/>uploads volume / S3)]
    end

    subgraph IoT
        MQ[Mosquitto MQTT broker]
        DEV[ESP32 bench]
        EMU[Device emulator<br/>Python]
    end

    LLM[[LLM API<br/>OpenAI]]

    UI --> CAD --> API
    WSC <--> CAD
    CAD --> SSE
    API <--> RD
    API <--> PG
    API --> EMB
    API --> LLM
    ENG <--> RD
    ENG --> PG
    AIW <--> RD
    AIW --> PG
    AIW --> EMB
    AIW --> LLM
    AIW --> FS
    API --> FS
    BR <--> MQ
    BR <--> RD
    DEV <--> MQ
    EMU <--> MQ
```

## 4. Backend modules

```
backend/app/
├── core/          config, db session, security (JWT, hashing), RBAC deps, logging
├── users/         users, groups, CSV import
├── courses/       courses, modules, skills, prerequisites
├── labs/          labs, tasks, variant generation, assignments
├── twins/         twin catalog API, runs API, telemetry queries, replay/export
├── sessions/      lab sessions, WS gateway (/ws/runs/{id})
├── assessment/    submissions, auto-check, reviews
├── tutor/         conversations, RAG retrieval, LLM tool loop, SSE
├── authoring/     AI lab generation
├── mastery/       BKT update, recommendations
├── analytics/     teacher dashboards (SQL views / materialized views)
├── devices/       devices, reservations, calibration jobs
└── llm/           provider adapter (OpenAI default), prompt templates, usage logging

engine/            twin-engine process
├── models/        base.py (TwinModel), pendulum.py, dc_motor.py, thermal.py
├── solver.py      RK4 fixed step
├── runner.py      RunLoop: pacing, controls, faults, frame batching
├── recorder.py    batched COPY into telemetry hypertable
├── residual.py    online anomaly detection for HIL runs
└── main.py        consumes run commands from Redis, supervises run tasks

bridge/            mqtt-bridge process (aiomqtt ⇄ Redis)
worker/            ai-worker (arq): ingest_document, grade_submission, calibrate_device, nightly_analytics
firmware/          ESP32 (MicroPython or Arduino)
emulator/          Python fake device speaking the same MQTT protocol
```

## 5. Twin engine design

### 5.1 Model interface

Every twin implements one small interface. The engine, recorder, API and frontend
only see this interface, which is what makes new twins cheap to add (NFR-12).

```python
class TwinModel(ABC):
    key: str                      # "pendulum"
    version: str                  # "1.0"
    param_schema: dict            # JSON Schema: units, min, max, step, default
    signals: list[SignalSpec]     # outputs: name, unit, label
    inputs: list[InputSpec]       # live inputs: setpoint, load, duty …
    dt: float                     # physics step, seconds

    def initial_state(self, p: Params) -> np.ndarray: ...
    def derivatives(self, t: float, x: np.ndarray, u: Inputs, p: Params) -> np.ndarray: ...
    def outputs(self, t: float, x: np.ndarray, u: Inputs, p: Params) -> dict[str, float]: ...
    def controller(self, t, y, u, p, mem) -> Inputs: ...      # optional (PID lives here)
    def metrics(self, run: RunData, p: Params) -> dict: ...   # period, overshoot, τ …
    def answers_env(self, p: Params) -> dict: ...             # values usable in answer_expr
```

### 5.2 Run loop

```
every frame (50 ms at 20 fps):
    apply pending control events (params, inputs, pause/reset, faults)
    repeat frame_dt / dt times:
        u = controller(...) if model has one
        x = rk4_step(derivatives, t, x, u, p, dt)
        t += dt
    y = outputs(t, x, u, p) + injected faults (noise / bias)
    if HIL: y_dev = latest device sample → residual = y_dev − y_sim → detector.update()
    publish frame to Redis channel  run:{id}:frames
    append frame to recorder buffer (flushed every 1 s with COPY)
sleep until next frame deadline (drift-corrected, monotonic clock)
```

- **Fixed step + real-time pacing.** Simulation time follows wall time. A "×N speed" mode
  is allowed for slow plants (thermal: ×10, ×30).
- **Frame batching.** If a client lags, the gateway sends the newest frames only. The server never queues unbounded data.
- **Determinism.** Same params + same control-event timeline give the same run. Replay is
  either reading telemetry back or re-simulating from the event log.
- **Isolation.** Each run is one asyncio task. A crash in one run marks it `failed` and
  doesn't touch others. The engine reports `tick_lag_ms` to Prometheus.

### 5.3 Session and run lifecycle

```mermaid
stateDiagram-v2
    [*] --> Created: start lab
    Created --> Active: workspace opened
    Active --> Running: Run
    Running --> Paused: Pause / WS lost
    Paused --> Running: Resume / reconnect < 60 s
    Paused --> Active: Stop / timeout
    Running --> Active: Stop (run closed, metrics computed)
    Running --> Failed: device lost / engine error
    Failed --> Active
    Active --> Submitted: Submit answers
    Submitted --> Graded: auto + AI grading done
    Graded --> Reviewed: teacher confirms
    Reviewed --> [*]
    Active --> Abandoned: due date passed, no submission
```

## 6. How it works: key flows

### 6.1 Student runs a simulation lab

```mermaid
sequenceDiagram
    autonumber
    actor S as Student
    participant FE as React app
    participant API as FastAPI
    participant RD as Redis
    participant EN as twin-engine
    participant DB as Postgres/Timescale

    S->>FE: Open assignment → Start lab
    FE->>API: POST /api/assignments/{id}/sessions
    API->>DB: create lab_session (+ variant if first time)
    API-->>FE: session, variant params, twin model schema
    FE->>API: WS /ws/sessions/{sid}  (JWT)
    S->>FE: Run
    FE->>API: {type:"run.start", params}
    API->>DB: insert twin_run
    API->>RD: XADD engine:commands {start run_id}
    RD-->>EN: command
    loop every 50 ms
        EN->>EN: RK4 substeps, outputs, metrics
        EN->>RD: PUBLISH run:{id}:frames
        RD-->>API: frame
        API-->>FE: {type:"frames", ...}
        FE->>FE: ring buffer → chart + 3D (interpolated at 60 fps)
    end
    EN->>DB: COPY telemetry (every 1 s)
    S->>FE: drag slider "damping = 0.3"
    FE->>API: {type:"control.set", params:{b:0.3}}
    API->>API: validate against param_schema
    API->>DB: insert control_event
    API->>RD: PUBLISH run:{id}:ctl
    RD-->>EN: apply on next frame
    S->>FE: Stop
    FE->>API: {type:"run.stop"}
    EN->>DB: close run, store metrics
    API-->>FE: {type:"run.summary", metrics}
```

### 6.2 Hardware-in-the-loop run (thermal bench)

```mermaid
sequenceDiagram
    autonumber
    actor S as Student
    participant API as FastAPI
    participant EN as twin-engine
    participant BR as mqtt-bridge
    participant MQ as Mosquitto
    participant DV as ESP32 bench

    S->>API: start run (mode = hardware)
    API->>API: reserve device (status busy)
    API->>EN: start run {run_id, device_id, calibrated params}
    EN->>BR: cmd start, duty=0 (via Redis)
    BR->>MQ: twinlab/dev/{id}/cmd  (QoS 1)
    MQ->>DV: cmd
    loop every 500 ms
        DV->>MQ: twinlab/dev/{id}/telemetry {T, duty, seq}
        MQ->>BR: telemetry
        BR->>EN: device sample (Redis)
        EN->>EN: simulate with same duty → T_sim, residual r = T − T_sim
        EN->>EN: anomaly detector (z-score / CUSUM)
        EN-->>API: frames {T_dev, T_sim, r} (+ anomaly event)
    end
    S->>API: setpoint 45 °C
    API->>EN: control.set
    EN->>BR: cmd duty (from PID controller in the twin)
    BR->>MQ: cmd → DV
    Note over DV: Firmware: clamp duty, cut off at 70 °C,<br/>heater off if no cmd/heartbeat for 10 s
    S->>API: stop
    EN->>BR: cmd safe_state (duty 0, fan on)
    API->>API: release device
```

In hardware mode the **PID runs in the twin engine** and sends duty commands down to the
device. The device only measures and actuates. This keeps the control algorithm visible
and editable by students, which is the learning goal.

### 6.3 Student asks the AI tutor

```mermaid
sequenceDiagram
    autonumber
    actor S as Student
    participant FE as React app
    participant API as FastAPI (tutor)
    participant RD as Redis
    participant EMB as embeddings
    participant DB as Postgres + pgvector
    participant LLM as LLM API (OpenAI)

    S->>FE: "Why does my motor overshoot so much?"
    FE->>API: POST /api/tutor/conversations/{cid}/messages (SSE)
    API->>API: rate-limit check, load assignment tutor_mode
    API->>RD: latest frame + run metrics
    API->>EMB: embed(question)
    API->>DB: hybrid search (vector + full-text) in course chunks → top 6
    API->>LLM: system prompt + lab context + twin snapshot + chunks + history + tools
    LLM-->>API: tool_use get_run_metrics
    API->>DB: metrics of current run
    API->>LLM: tool_result
    LLM-->>API: streamed answer + tool_use propose_parameters {Kd: 0.05}
    API-->>FE: SSE tokens, citations, proposal card
    S->>FE: Apply
    FE->>API: WS control.set {Kd:0.05} (actor = student, via tutor)
    API->>DB: store messages, tokens, citations
```

### 6.4 Submission and grading

```mermaid
sequenceDiagram
    autonumber
    actor S as Student
    participant API as FastAPI
    participant Q as Redis (arq)
    participant W as ai-worker
    participant LLM as LLM API (OpenAI)
    participant DB as Postgres
    actor T as Teacher

    S->>API: POST /api/sessions/{sid}/submission {answers, conclusion}
    API->>API: numeric/choice tasks → evaluate answer_expr(variant) → score now
    API->>DB: submission (status auto_graded) + answers
    API-->>S: instant results for numeric tasks
    API->>Q: enqueue grade_text(submission_id)
    Q->>W: job
    W->>LLM: rubric + task + student conclusion + run metrics (structured output)
    LLM-->>W: {criteria scores, feedback}
    W->>DB: ai_score, ai_feedback, BKT update per task skill
    T->>API: open review queue
    API-->>T: submission + AI suggestion
    T->>API: confirm / override score + comment
    API->>DB: final_score, status reviewed
```

### 6.5 Course material ingestion

1. Teacher uploads a file → stored in `/uploads`, `documents.status = uploaded`, job enqueued.
2. ai-worker extracts text (PyMuPDF for PDF, python-docx for DOCX) page by page.
3. Text is split into ~500-token chunks with ~80-token overlap, keeping heading and page numbers.
4. Chunks are embedded (bge-m3, 1024-dim) in batches and saved with a `tsvector` for keyword search.
5. Status → `ready` (or `failed` with an error message shown to the teacher).

## 7. Deployment

```mermaid
flowchart TB
    subgraph VPS["VPS / university server (Docker Compose)"]
        caddy[caddy :443]
        api[api — uvicorn x2]
        engine[twin-engine x1..N]
        worker[ai-worker]
        bridge[mqtt-bridge]
        tei[embeddings — TEI bge-m3]
        pg[(postgres — timescaledb-ha pg16<br/>pgvector included)]
        redis[(redis 7)]
        mqtt[mosquitto :8883 TLS]
        prom[prometheus + grafana<br/>optional]
    end
    browser((Browsers)) -->|HTTPS/WSS 443| caddy
    caddy --> api
    caddy -->|static| caddy
    esp((ESP32 bench)) -->|MQTT TLS 8883| mqtt
    api --- redis & pg & tei
    engine --- redis & pg
    worker --- redis & pg & tei
    bridge --- mqtt & redis
```

| Service | Image / runtime | Notes |
|---------|-----------------|-------|
| caddy | `caddy:2` | Auto HTTPS. Serves built SPA and proxies `/api`, `/ws` |
| api | Python 3.12 + uvicorn | Stateless; any number of replicas thanks to Redis pub/sub |
| twin-engine | Python 3.12 + NumPy | Each instance claims runs from a Redis stream consumer group |
| ai-worker | Python 3.12 + arq | Ingestion, grading, calibration, nightly analytics |
| mqtt-bridge | Python 3.12 + aiomqtt | Topic ⇄ Redis translation, device heartbeat tracking |
| embeddings | HuggingFace TEI (CPU) | `BAAI/bge-m3`; can swap to a smaller model on weak servers |
| postgres | `timescale/timescaledb-ha:pg16` | Has TimescaleDB + pgvector. Daily `pg_dump` backup |
| redis | `redis:7` | Pub/sub, streams, arq queue, rate-limit counters |
| mosquitto | `eclipse-mosquitto:2` | TLS, password file / ACL per device |

CI (GitHub Actions): lint (ruff, oxlint), type-check (mypy, tsc), tests (pytest, Vitest),
build images, then deploy over SSH on tag. This is the same approach as `kz_quiz`.

## 8. Repository layout

```
twinlab/
├── backend/        FastAPI app + alembic migrations + tests
├── engine/         twin engine + models + tests (validated against analytic solutions)
├── bridge/         mqtt-bridge
├── worker/         ai-worker jobs
├── frontend/       React + Vite SPA
├── firmware/       ESP32 code
├── emulator/       fake device
├── notebooks/      Jupyter: model derivation, validation, calibration experiments (thesis figures)
├── deploy/         Caddyfile, mosquitto.conf, compose overrides
├── docs/           these documents
└── docker-compose.yml
```

## 9. Security design

| Threat | Control |
|--------|---------|
| Stolen session | Short-lived JWT access + rotating refresh in httpOnly SameSite cookie |
| Privilege escalation | RBAC dependency on every route. Ownership checks (teacher owns course; student owns session) |
| WS abuse | JWT checked on connect; per-connection control rate limit (20 msg/s); schema validation |
| Unsafe device commands | Server-side limits from `param_schema` + firmware hard limits + watchdog |
| Rogue device | MQTT TLS, per-device username/password, ACL: a device can only publish/subscribe its own topics |
| Prompt injection via uploaded PDFs | Retrieved text is wrapped as *data*. Tools are read-only or need student confirmation; the tutor can't grade or change scores |
| Answer leakage through tutor | Expected answers never enter the tutor context; `hints` mode system rules; output check for exact expected values |
| File upload | Size and MIME limits, stored outside web root, text extraction only (no execution) |

## 10. Key design decisions (ADR summary)

| # | Decision | Alternatives | Why |
|---|----------|--------------|-----|
| ADR-1 | **Simulate on the server**, render on the client | Simulate in browser (JS/WASM) | One source of truth for HIL, recording, replay, teacher live view and AI context. Latency hidden by client interpolation |
| ADR-2 | Modular monolith + 3 workers | Microservices | Small team. Real-time isolation is still achieved |
| ADR-3 | **One Postgres** with TimescaleDB + pgvector | InfluxDB + separate vector DB | One system to run, back up, join and explain in the thesis |
| ADR-4 | **MQTT** for devices | HTTP polling, raw WebSocket | Lightweight on ESP32, QoS, Last Will for presence, standard in IoT/DT |
| ADR-5 | WebSocket for twin stream, **SSE** for tutor tokens | One WS for all | Twin needs two-way low latency. Tutor is request → stream, and SSE is simpler and proxy-friendly |
| ADR-6 | **LLM writes text, the model computes numbers** | LLM computes answers | Physics correctness and fair grading. LLM output is never the source of a correct value |
| ADR-7 | LLM behind a provider adapter | Direct SDK calls everywhere | Swap model/provider via config, mock in tests, log tokens in one place |
| ADR-8 | Local multilingual embeddings (bge-m3) | Paid embedding API | RU/KZ/EN quality, no per-call cost, materials stay on our server |

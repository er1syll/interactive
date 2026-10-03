# 08 — Backend API

Three interfaces:
1. **REST** (`/api/...`) for all CRUD and actions. JSON, documented by FastAPI OpenAPI at `/api/docs`.
2. **WebSocket** (`/ws/sessions/{id}`) for the live twin stream and controls.
3. **MQTT** (`twinlab/dev/...`) between devices and the mqtt-bridge.

Plus **SSE** for tutor responses and internal **Redis** channels between processes.

## 1. Conventions

| Item | Rule |
|------|------|
| Auth | `Authorization: Bearer <access JWT>`; refresh via httpOnly cookie at `POST /api/auth/refresh` |
| IDs | UUID strings |
| Time | ISO 8601 UTC (`2026-11-20T09:15:00Z`) |
| Pagination | `?limit=50&cursor=<opaque>` → `{items, next_cursor}` |
| Errors | `{"error": {"code": "param_out_of_range", "message": "...", "details": {...}}}` with proper HTTP status |
| Roles | Shown per endpoint: **S** student, **T** teacher, **A** admin. Ownership is always checked as well |
| Rate limits | Failed logins: 10/min per email + IP (a classroom behind one NAT isn't blocked). Tutor 30/h/student. AI authoring 20/h/teacher. General 300/min/user |

## 2. REST endpoints

### Auth & users
| Method | Path | Role | Description |
|--------|------|------|-------------|
| POST | `/api/auth/login` | — | Email + password → access token + user (refresh token in an httpOnly, SameSite=Strict cookie, path `/api/auth`) |
| POST | `/api/auth/refresh` | — | New access token from refresh cookie |
| POST | `/api/auth/logout` | any | Revoke refresh token |
| GET | `/api/me` | any | Current user, role, locale, groups |
| PATCH | `/api/me` | any | Update name, locale, password |
| GET | `/api/users` | A | List/filter users |
| POST | `/api/users` | A | Create user |
| POST | `/api/users/import` | A | CSV import (`full_name,email,group`) → report |
| GET/POST | `/api/groups` | T, A | List / create groups |
| GET | `/api/groups/{id}/members` | T, A | Members |

### Courses & content
| Method | Path | Role | Description |
|--------|------|------|-------------|
| GET | `/api/courses` | any | Courses visible to me |
| POST | `/api/courses` | T | Create course |
| GET/PATCH/DELETE | `/api/courses/{id}` | T (owner) | Read / update / archive |
| POST | `/api/courses/{id}/groups` | T | Offer course to a group |
| GET/POST | `/api/courses/{id}/modules` | T | Modules |
| GET/POST | `/api/courses/{id}/skills` | T | Skills (+ BKT params) |
| PUT | `/api/skills/{id}/prerequisites` | T | Set prerequisite list (cycle check) |
| POST | `/api/courses/{id}/documents` | T | Upload material (multipart) → `202` + document (status `uploaded`) |
| GET | `/api/courses/{id}/documents` | S, T | List materials + status |
| GET | `/api/documents/{id}/file` | S, T | Download/view file (`#page=` supported by viewer) |

### Twins catalog
| Method | Path | Role | Description |
|--------|------|------|-------------|
| GET | `/api/twin-models` | any | Catalog: key, name, param/signal/input schema, supports_hardware |
| GET | `/api/twin-models/{key}` | any | One model incl. theory Markdown |
| PATCH | `/api/twin-models/{key}` | A | Enable/disable, edit description |

### Labs & assignments
| Method | Path | Role | Description |
|--------|------|------|-------------|
| GET/POST | `/api/modules/{id}/labs` | T | Labs in a module |
| GET/PATCH | `/api/labs/{id}` | T | Lab with tasks |
| PUT | `/api/labs/{id}/tasks` | T | Replace ordered task list (validated: expressions, skills) |
| POST | `/api/labs/{id}/validate` | T | Dry-run validation report (expressions over 20 random variants) |
| POST | `/api/labs/ai-draft` | T | **AI lab draft** `{module_id, twin_model_key, topic, objectives?, n_tasks, difficulty, language}` → validated `LabDraft` + `generation_id` |
| POST | `/api/labs/{id}/publish` | T | draft → published |
| POST | `/api/labs/{id}/preview-session` | T | Start a sandbox session as a student |
| POST | `/api/assignments` | T | `{lab_id, group_id, opens_at, due_at, tutor_mode, max_attempts}` |
| GET | `/api/assignments` | any | Role-scoped list: student → their groups' assignments with `my_progress`; teacher → ones they assigned or in their courses; admin → all |
| GET | `/api/assignments/{id}` | S, T | Detail (+ my attempts for S) |

### Sessions & runs
| Method | Path | Role | Description |
|--------|------|------|-------------|
| POST | `/api/assignments/{id}/sessions` | S | Start (201) or resume the active (200) session `{mode}` → session + variant params + twin schema. First attempt creates the student's variant |
| GET | `/api/sessions/{id}` | S (own), T | Session state, runs, draft answers |
| PUT | `/api/sessions/{id}/draft` | S | Save answer drafts |
| GET | `/api/sessions/{id}/runs` | S, T | Runs with metrics |
| GET | `/api/runs/{id}/telemetry?signals=theta,omega&from=&to=&max_points=2000` | S, T | Downsampled series (Timescale `time_bucket` / LTTB) |
| GET | `/api/runs/{id}/telemetry.csv` | S, T | Full CSV export |
| GET | `/api/runs/{id}/events` | S, T | Control events (replay) |
| POST | `/api/sandbox/{twin_key}/sessions` | any | Ungraded free-play session |

Run start/stop/control goes over **WebSocket** (section 3), not REST.

### Assessment
| Method | Path | Role | Description |
|--------|------|------|-------------|
| POST | `/api/sessions/{id}/submission` | S | Submit `{answers: [{task_id, answer}], conclusion_md}` → instant results for numeric/choice/observation/goal tasks |
| GET | `/api/submissions/{id}` | S (own), T | Result: per task, AI feedback (when ready), final score |
| GET | `/api/review?assignment_id=&status=` | T | Review queue |
| PATCH | `/api/submissions/{id}/review` | T | `{final_score, teacher_comment, answer_overrides[]}` → status `reviewed` |

### AI tutor
| Method | Path | Role | Description |
|--------|------|------|-------------|
| POST | `/api/tutor/conversations` | S | `{session_id?, course_id}` → conversation |
| GET | `/api/tutor/conversations/{id}/messages` | S (own), T | History |
| POST | `/api/tutor/conversations/{id}/messages` | S | `{content}` → **SSE stream** (section 4) |
| POST | `/api/tutor/messages/{id}/feedback` | S | `{rating: 1 \| -1, comment?}` |

### Mastery & analytics
| Method | Path | Role | Description |
|--------|------|------|-------------|
| GET | `/api/me/mastery?course_id=` | S | Skills with `p_mastery` |
| GET | `/api/me/recommendations` | S | Top 3 next labs with reasons |
| GET | `/api/analytics/courses/{id}/mastery?group_id=` | T | Student × skill matrix |
| GET | `/api/analytics/assignments/{id}/tasks` | T | Per-task correctness, attempts, time |
| GET | `/api/analytics/courses/{id}/tutor-topics?group_id=&days=7` | T | Clustered question topics + counts |
| GET | `/api/analytics/assignments/{id}/live` | T | Active sessions snapshot (then WS `/ws/monitor/{assignment_id}` for updates) |

### Devices
| Method | Path | Role | Description |
|--------|------|------|-------------|
| GET | `/api/devices` | T, A | Devices + status + last seen |
| POST | `/api/devices` | A | Register device → MQTT credentials shown once |
| PATCH | `/api/devices/{id}` | A | Name, maintenance mode |
| POST | `/api/devices/{id}/calibrate` | A | Start calibration run (async job) → `job_id` |
| GET | `/api/devices/{id}/calibrations` | A | History with RMSE / R² |
| GET | `/api/runs/{id}/anomalies` | S, T | Anomalies of a run |
| POST | `/api/anomalies/{id}/ack` | T | Acknowledge |

### System
| Method | Path | Role | Description |
|--------|------|------|-------------|
| GET | `/api/health` | — | Liveness (DB, Redis, engine heartbeat) |
| GET | `/metrics` | internal | Prometheus metrics |
| GET | `/api/admin/llm-usage?from=&to=` | A | Tokens, cached share and estimated cost by feature |

## 3. WebSocket protocol: `/ws/sessions/{session_id}`

Connect with `?token=<access JWT>` (browsers can't set headers on WS). The server checks that
the session belongs to the user. Teachers can connect read-only (`?observe=1`).

Every message is JSON with a `type`. Client messages may carry `req` (request id) and get
an `ack` / `error` with the same `req`.

### Client → server
| type | payload | Notes |
|------|---------|-------|
| `run.start` | `{params?, speed?}` | Uses variant params + allowed overrides → `run.started` |
| `run.pause` / `run.resume` | — | |
| `run.reset` | `{params?}` | Stops current run and starts a new one with changed non-live params |
| `run.stop` | — | → `run.summary` |
| `control.set` | `{params?: {k: v}, inputs?: {k: v}, via?: "tutor"}` | Live params / inputs, validated against schema |
| `fault.inject` | `{kind, signal, magnitude}` | Teacher/sandbox only |
| `stream.pause` / `stream.resume` | `{last_seq?}` | Tab hidden/visible. Resume returns missed frames or a snapshot |
| `ping` | — | Every 15 s |

### Server → client
| type | payload |
|------|---------|
| `hello` | `{session, run?: current run, schema, server_time}` |
| `run.started` | `{run_id, params, t0, frame_dt, signals}` |
| `frames` | `{run_id, seq, frames: [{t, v: {theta: 0.17, omega: -0.4, ...}}]}` |
| `run.metrics` | `{run_id, metrics}` (live, ~1/s) |
| `run.summary` | `{run_id, status, metrics, duration_s}` |
| `anomaly` | `{run_id, id, signal, severity, t_start, t_end, description}` |
| `device.status` | `{device_id, status}` |
| `ack` / `error` | `{req, code?, message?}` |
| `pong` | — |

Example:
```json
{"type":"control.set","req":"c17","params":{"Kd":5}}
{"type":"ack","req":"c17"}
{"type":"frames","run_id":"8c1…","seq":412,"frames":[{"t":13.70,"v":{"omega":1.02,"omega_ref":1.0,"i":0.31,"V":3.9}}]}
```

Frame size is kept small: signal names are sent once in `run.started`, so frames can switch to
an array form `{"t":13.7,"v":[1.02,1.0,0.31,3.9]}` as an optimization.

## 4. Tutor SSE stream

`POST /api/tutor/conversations/{id}/messages` responds with `Content-Type: text/event-stream`:

```
event: meta
data: {"message_id": 981, "context": {"run_id": "…", "snapshot": {"Kp":180,"overshoot_pct":31}}}

event: token
data: {"text": "Your proportional gain"}

event: token
data: {"text": " is high and …"}

event: tool
data: {"name": "highlight_chart", "input": {"signal":"omega","t_start":0.1,"t_end":0.6,"label":"first peak"}}

event: citation
data: {"n": 1, "document_id": "…", "title": "Lecture 6 — PID control", "page": 14}

event: tool
data: {"name": "propose_parameters", "input": {"changes": {"Kd": 5}, "reason": "Watch the first peak."}}

event: done
data: {"usage": {"input": 5210, "cached": 4630, "output": 212}}
```
`event: error` carries `{code: "rate_limited" | "llm_unavailable" | "refused", message}`.

## 5. MQTT (devices ⇄ mqtt-bridge)

Broker: Mosquitto, TLS on 8883 (or WSS 443 when only HTTPS is open). Each device has its own
username/password. ACL: a device may only use `twinlab/dev/{its_id}/#`.

| Topic | Direction | QoS | Retained | Payload |
|-------|-----------|-----|----------|---------|
| `twinlab/dev/{id}/status` | device → | 1 | yes | `"online"` / `"offline"` (LWT) |
| `twinlab/dev/{id}/telemetry` | device → | 0 | no | `{"seq":1023,"ts":1763625300123,"T":41.81,"duty":0.62,"fan":0,"rssi":-58}` |
| `twinlab/dev/{id}/cmd` | → device | 1 | no | `{"seq":88,"duty":0.62,"fan":0}` or `{"seq":89,"action":"safe_state"}` |
| `twinlab/dev/{id}/ack` | device → | 1 | no | `{"seq":88,"ok":true}` / `{"seq":88,"ok":false,"err":"limit"}` |
| `twinlab/dev/{id}/alarm` | device → | 1 | no | `{"code":"overtemp","T":70.4}` / `{"code":"sensor_error"}` |
| `twinlab/dev/{id}/info` | device → | 1 | yes | `{"fw":"1.2.0","model":"thermal_chamber","sensor":"DS18B20"}` |

Telemetry uses QoS 0 because it is high-rate and the latest value matters more than every value.
Commands and alarms use QoS 1 (at least once, deduplicated by `seq`).

## 6. Internal Redis channels

| Key / channel | Type | Producer → consumer | Content |
|---------------|------|---------------------|---------|
| `engine:commands` | Stream (consumer group `engines`) | api → twin-engine | start/stop run with full config |
| `run:{id}:ctl` | Pub/Sub | api → engine | control events |
| `run:{id}:frames` | Pub/Sub | engine → api (WS gateway) | frames, metrics, anomalies |
| `run:{id}:recent` | Stream (MAXLEN ~600) | engine | Last ~20 s of frames for reconnect |
| `run:{id}:state` | Hash | engine | Latest values + metrics (read by the tutor) |
| `dev:{id}:telemetry` | Pub/Sub | bridge → engine | device samples |
| `dev:{id}:cmd` | Pub/Sub | engine → bridge | device commands |
| `dev:{id}:lease` | String with TTL | api | Device reservation (session id) |
| `arq:queue` | arq | api → ai-worker | ingest, grade, calibrate jobs |
| `rl:{user}:{bucket}` | Counter with TTL | api | Rate limiting |

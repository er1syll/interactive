# 07 — Frontend Design

## 1. Principles

1. **The workspace is the product.** Most of the effort goes into one screen: twin + controls + charts + tasks + tutor.
2. **60 fps visuals from a 20–30 fps stream.** Live data never goes through React state. It
   goes into a ring buffer, and the 3D/chart render loops read from it directly.
3. **Twins are plugins.** Adding a twin means adding a folder with a scene. Controls are generated from the backend `param_schema`.
4. **Same stack as `kz_quiz`.** React 19 + TS + Vite + Tailwind, so nothing new to learn except 3D.

## 2. Stack

| Concern | Library | Why |
|---------|---------|-----|
| Build / dev | Vite 8, TypeScript strict | Fast HMR, already used |
| Styling | Tailwind CSS 4 + a few headless primitives (Radix UI: dialog, slider, tabs, tooltip) | Accessible primitives, own look |
| Routing | React Router (data routers, lazy routes) | Role-based route trees, code splitting |
| Server state | TanStack Query | Caching, retries, invalidation for REST |
| Client state | Zustand | Small stores. `subscribe` without re-render (for live data) |
| 3D | three.js + **React Three Fiber** + drei | Declarative scenes, `useFrame` render loop |
| Live charts | **uPlot** | Handles 10k+ points at 60 fps, tiny bundle |
| Dashboard charts | Recharts | Simple bar/line/heatmap for analytics |
| Forms | React Hook Form + Zod | Lab editor, validation mirrors Pydantic schemas |
| Markdown / math | react-markdown + remark-math + rehype-katex | Instructions, tutor answers with LaTeX |
| i18n | i18next + react-i18next | RU / KZ / EN, lazy-loaded namespaces |
| API types | `openapi-typescript` generated from FastAPI's OpenAPI | Typed client, no drift |
| Tests | Vitest + Testing Library, Playwright (E2E) | Unit + full flows |

## 3. Routes

```
/login                               public
/                                    → redirect by role

Student
/dashboard                           assigned labs, mastery, recommendations
/courses                             my courses
/courses/:courseId                   modules, labs, materials
/labs/:assignmentId                  lab intro: objectives, mode, attempts, [Start]
/workspace/:sessionId                ★ Lab Workspace
/workspace/:sessionId/submit         review answers → submit
/results                             all submissions and scores
/results/:submissionId               per-task results, AI feedback, teacher comment
/sandbox/:twinKey                    free play with any twin (no grading)

Teacher
/t/courses                           list + create
/t/courses/:id                       modules, skills graph, materials (upload + status)
/t/labs/:labId/edit                  ★ Lab editor (manual + AI draft)
/t/labs/:labId/preview               open workspace as a student
/t/assignments                       assign lab to group, dates, tutor mode
/t/review                            submissions queue (AI suggestion → confirm)
/t/review/:submissionId              single review, run replay, tutor transcript
/t/analytics/:courseId               ★ group × skill heatmap, task stats, tutor topics
/t/live/:assignmentId                live monitor of active sessions

Admin
/a/users                             users, groups, CSV import
/a/twins                             twin catalog
/a/devices                           device status, calibration, maintenance
/a/system                            health: engine lag, WS clients, LLM tokens/cost
```

Each role tree is a lazy-loaded chunk. Three.js loads only on `/workspace`, `/sandbox` and `/t/labs/*/preview`.

## 4. Key screens

### 4.1 Lab Workspace (student)

```
┌────────────────────────────────────────────────────────────────────────────────────────────┐
│ < Physics I / Lab 2: Pendulum period     23:41 left   Mode: Simulation v   [Submit]        │
├──────────────────┬──────────────────────────────────────────────┬──────────────────────────┤
│ TASKS            │                                              │ CONTROLS                 │
│ [v] 1 Period L1  │                 3D VIEWPORT                  │ [> Run] [|| ] [Reset]    │
│ [>] 2 Period L2  │                                              │ Speed  x1 v              │
│ [ ] 3 Large angle│                     ===o===                  │ -- Geometry ----------   │
│ [ ] 4 Damping    │                        \                     │ L   1.20 m   (locked)    │
│                  │                         \                    │ m   |--o-------| 1.0kg   │
│ -- Task 2 ------ │                          ( )  ..trail..      │ -- Environment -------   │
│ Measure the      │                                              │ g   Earth v              │
│ period for       │ [Phase portrait] [Energy] [Vectors] [2D]     │ b   |-o--------| 0.02    │
│ L = 1.20 m and   │                                              │ th0 |----o-----| 10 deg  │
│ compare with T0. │                                              │ -- Run metrics -------   │
│                  │----------------------------------------------│ Period   2.198 s         │
│ T = [______] s   │ CHARTS  [x]theta [x]omega [ ]E   || CSV Cmp  │ Decay    0.97 /cycle     │
│ [Save answer]    │  /\    /\    /\    /\    /\    /\    /\      │ Energy loss  3.1 %       │
│                  │ /  \  /  \  /  \  /  \  /  \  /  \  /  \     │                          │
│ > Theory         │     \/    \/    \/    \/    \/    \/         │ Runs: #1 #2 #3  v        │
│ > Materials      │  0s        5s         10s        15s         │                          │
└──────────────────┴──────────────────────────────────────────────┴──────────────────────────┘
                                                                      [Tutor] opens a drawer
```

| Zone | Content | Behavior |
|------|---------|----------|
| Top bar | Breadcrumb, time left, mode switch (Simulation / Hardware, plus device status), Submit | Hardware option disabled with a reason if no free device |
| Left: Tasks | Task list with status, current task text (Markdown + KaTeX), answer inputs, theory and materials links | Answers auto-save (debounced) to a draft. Observation tasks: "Pick on chart" button |
| Center: Viewport | R3F scene from the twin registry, overlay toggles, 2D fallback | Orbit camera, reset view. Pauses rendering when the tab is hidden |
| Center: Charts | uPlot with signal toggles, pause/scroll, zoom, CSV export, compare runs (overlay ≤ 3) | Shaded bands for anomalies and tutor highlights |
| Right: Controls | Generated from `param_schema`: sliders, selects, toggles, grouped by `x-group`. Locked params greyed out | Live params send immediately (throttled 10/s). Others enabled only when stopped |
| Right: Metrics | Live and final run metrics from the server | Updates on `run.metrics` / `run.summary` |
| Tutor drawer | Chat (see 4.2) | Resizable, remembers open state |

Observation-task flow: student clicks **Pick on chart**, then clicks two peaks. The times are filled in, and
`run_id` + times are saved as the answer, so the server checks them against that run's telemetry.

### 4.2 AI tutor drawer

```
┌──────────────────────────────────────────────────┐
│ AI Tutor - Lab 3 (hints mode)                [x] │
├──────────────────────────────────────────────────┤
│ Context: run #4  Kp=180 Ki=40 Kd=0  OS 31%       │
│                                                  │
│                   Why is my overshoot so big?    │
│                                                  │
│ Your proportional gain is high and there is no   │
│ damping term. What does the D term react to?     │
│ Look at how fast e(t) changes at t = 0.2 s. [1]  │
│                                                  │
│ +-- Proposed change ---------------------------+ │
│ | Kd: 0 -> 5                                   | │
│ | Watch the first peak on the omega chart.     | │
│ |               [Apply]  [Dismiss]             | │
│ +----------------------------------------------+ │
│                                                  │
│ [1] Lecture 6 - PID control, p. 14               │
│                                                  │
│ [ Ask about this lab...                  ] [>]   │
└──────────────────────────────────────────────────┘
```

- **Context chip** at the top shows what the tutor sees (transparency for the student).
- Streaming via `fetch` + `ReadableStream` reading SSE events: `token`, `citation`, `tool` (proposal / highlight), `done`, `error`.
- Proposal card → **Apply** sends a normal `control.set` over WS with `via: "tutor"` (logged as such).
- Citations open the PDF viewer at the page (`pdf.js`, lazy-loaded).
- Thumbs up/down per answer is stored for evaluation.
- In `off` mode the button is hidden. In `hints` mode a small badge explains why answers are partial.

### 4.3 Student dashboard

```
┌───────────────────────────────────────────────────────────────────────────────────────────────┐
│ TwinLab    Dashboard  Courses  Results            RU|KZ|EN    Aigerim S. v                    │
├────────────────────────────────────────────────────────┬──────────────────────────────────────┤
│ MY LABS (assigned)                                     │ MY SKILLS                            │
│                                                        │                                      │
│ Lab 3  DC motor: P vs PI     due Oct 28  [Continue]    │ Pendulum period      #########- 0.93 │
│ Lab 4  PID tuning            due Nov 04  [Start]       │ Energy & damping     ######---- 0.61 │
│ Lab 2  Pendulum period       graded  9.0/10            │ P / PI control       ####------ 0.42 │
│                                                        │ PID tuning           ##-------- 0.20 │
│ RECOMMENDED NEXT                                       │                                      │
│ > Lab 4 PID tuning: you're at 0.42 on P/PI             │ RECENT FEEDBACK                      │
│   control, and this lab builds on it.                  │ Lab 2: 'Good link between L and T;   │
│ > Practice: damping (sandbox, 10 min)                  │  add error sources.' - teacher       │
└────────────────────────────────────────────────────────┴──────────────────────────────────────┘
```

### 4.4 Lab editor (teacher)

```
┌────────────────────────────────────────────────────────────────────────────┐
│ Lab editor: Lab 4 PID tuning (draft)     [Preview as student] [Publish]    │
├────────────────────────────────────────────────────────────────────────────┤
│ Module: 3 Feedback control    Twin: DC motor + PID v    Mode: any v        │
│                                                                            │
│ [Generate with AI]  Topic: PID tuning, specs   Tasks: 5   Level: mid v     │
│                                                                            │
│ OBJECTIVES (markdown)                 VARIANT RULES                        │
│ [ ...                         ]       J   0.008 - 0.015  step 0.001        │
│                                       b   0.08  - 0.12   step 0.01         │
│ TASKS                                 Kp/Ki/Kd  free (student tunes)       │
│ 1 numeric  Open-loop time constant    locked: R, La                        │
│   answer_expr: tau_ol     tol 3%  skill ctrl.first_order    [ok]           │
│ 2 numeric  P-only steady-state error                                       │
│   answer_expr: 1/(1+Kp*K0) tol 5% skill ctrl.p_control      [ok]           │
│ 3 goal     OS<5%, ts<2s, ess<1%           skill ctrl.pid.tuning [ok]       │
│ 4 text     Explain windup at Vmax=12V  rubric (3 criteria)  [ok]           │
│ 5 numeric  'Kp * slope'  -> unknown symbol 'slope'        [fix]            │
│ [+ Add task]                                                               │
└────────────────────────────────────────────────────────────────────────────┘
```

- **Generate with AI** fills the form from a validated draft. Items that failed validation show `[fix]`.
- The expression field has autocomplete for parameter and `answers_env` names, and shows a live value for default params.
- **Preview as student** opens the real workspace with a random variant (sandbox run, nothing graded).

### 4.5 Teacher analytics

```
┌────────────────────────────────────────────────────────────────────┐
│ Analytics   Group VT-22-1   Control Theory   last 30 days v        │
├────────────────────────────────────────────────────────────────────┤
│                                                                    │
│ SKILL MASTERY            Period  Damping  P/PI   PID    Ident.     │
│ Aigerim S.               0.97    0.88     0.71   0.40   0.12       │
│ Daniyar K.               0.95    0.52     0.33   0.18   0.10       │
│ Madina T.   (at risk)    0.61    0.30     0.22   0.15   0.08       │
│ ...                                                                │
│ Group average            0.86    0.63     0.48   0.29   0.11       │
│                                                                    │
│ TASK STATS (Lab 4)              TUTOR TOPICS (this week)           │
│ T1 open-loop tau    82% ok      1. integral windup       (23)      │
│ T3 PID goal         41% ok      2. what is settling time (17)      │
│ T5 windup (text)    avg 2.1/4   3. derivative kick       (11)      │
└────────────────────────────────────────────────────────────────────┘
```
In the real UI the heatmap cells are colored by value (sequential palette, legend 0 → 1).
Click a student to open their sessions, runs (replay) and tutor transcripts.

### 4.6 Other screens (short)
- **Review queue:** table of submissions (student, lab, auto score, AI score, late flag). The detail view shows answers vs. expected, AI rubric breakdown, run replay player and tutor transcript. Confirm / override / comment.
- **Live monitor:** grid of cards, one per active student: status, current task, mini-chart of the main signal, tutor message count, "needs help" flag.
- **Devices (admin):** table with status dot (online/busy/offline/maintenance), last seen, firmware, calibrated params + RMSE, [Calibrate], [Maintenance on/off], live readout.

## 5. Workspace component tree

```
<WorkspacePage sessionId>
├── <SessionProvider>                 loads session, variant, twin schema (TanStack Query)
│   ├── <TwinStreamProvider>          opens WS, writes frames into liveStore
│   ├── <TopBar> (Timer, ModeSwitch, SubmitButton)
│   ├── <ResizablePanels>
│   │   ├── <TaskPanel>
│   │   │   ├── <TaskList/>
│   │   │   ├── <TaskView task> → <NumericAnswer|ChoiceAnswer|TextAnswer|ObservationAnswer|GoalAnswer/>
│   │   │   └── <TheoryLinks/>
│   │   ├── <CenterColumn>
│   │   │   ├── <TwinViewport>  → <Canvas><registry[twinKey].Scene/><Overlays/></Canvas>
│   │   │   └── <LiveChart signals runIds/>           uPlot wrapper
│   │   └── <ControlPanel>
│   │       ├── <RunControls/>                        run / pause / reset / speed
│   │       ├── <SchemaForm schema=param_schema/>     auto-generated controls
│   │       ├── <InputControls schema=input_schema/>  setpoint, load, fan …
│   │       └── <MetricsPanel/>
│   └── <TutorDrawer conversation/>
│       ├── <MessageList/> (<Markdown/>, <Citation/>, <ProposalCard/>)
│       └── <Composer/>
```

## 6. State architecture

| State | Where | Notes |
|-------|-------|-------|
| Server data (session, lab, tasks, runs, submissions) | TanStack Query | Query keys per resource; invalidated by WS events (`run.summary` → runs list) |
| Live telemetry | `liveStore` (Zustand, vanilla) holding **typed-array ring buffers** per signal | Written by the WS handler. Read by `useFrame` and uPlot via `getState()`, **never via React re-render** |
| Current params / run status | `twinStore` (Zustand) | Low-frequency. Normal React subscriptions |
| Answer drafts | `useTaskDraft` → local state + debounced `PUT /draft` | Survives reload |
| UI (panel sizes, drawer open, chart toggles) | `uiStore` + `localStorage` (try/catch) | Per-device preferences |
| Auth | `authStore` + httpOnly refresh cookie | Access token in memory only |

### Ring buffer
```ts
interface SignalBuffer {
  t: Float64Array;        // capacity e.g. 30 fps × 600 s = 18 000
  v: Float32Array;
  head: number;           // next write index
  size: number;
}
// liveStore: { runId, signals: Record<string, SignalBuffer>, lastFrameAt, latest: Record<string, number> }
```

## 7. Real-time pipeline

```
WS message "frames" (batch of 1–3 frames, ~20–30/s)
   → TwinStreamProvider.onmessage
       → liveStore.push(frames)              (no React update)
       → if frame has events (anomaly, metrics) → twinStore / Query cache update

requestAnimationFrame (60 fps)
   ├─ R3F useFrame: state = interpolate(latest two frames, now − renderDelay)
   │                 → set rod angle / shaft rotation / heater glow
   └─ LiveChart: every 2nd rAF → uPlot.setData(view of ring buffer)
```

- **Render delay ~70 ms**: the scene draws slightly in the past and interpolates between two
  real frames. Motion stays smooth even with jitter. This is the standard approach from networked games.
- **Backpressure:** if the tab is hidden, the client sends `stream.pause`. The server keeps simulating and only sends metrics.
- **Reconnect:** exponential backoff (0.5 s → 8 s). On reconnect the client sends `resume {last_seq}`
  and the server replies with missed frames from Redis (≤ 10 s window) or a full snapshot.
- **Control throttling:** slider drags send ≤ 10 msgs/s, with the final value always sent on release.

## 8. Twin plugin registry

```ts
// frontend/src/twins/types.ts
export interface TwinPlugin {
  key: string;                                   // matches twin_models.key
  Scene: React.ComponentType<SceneProps>;        // R3F scene, reads liveStore in useFrame
  Scene2D?: React.ComponentType<SceneProps>;     // SVG fallback for weak GPUs
  overlays?: OverlayDef[];                       // toggles: vectors, phase portrait …
  defaultSignals: string[];                      // shown on the chart initially
  signalColors?: Record<string, string>;
  BlockDiagram?: React.ComponentType;            // optional (DC motor loop)
}

// frontend/src/twins/registry.ts
export const registry: Record<string, () => Promise<TwinPlugin>> = {
  pendulum:        () => import("./pendulum"),
  dc_motor_pid:    () => import("./dcMotor"),
  thermal_chamber: () => import("./thermal"),
};
```

The **controls are not part of the plugin**. `<SchemaForm>` builds them from `param_schema`:
`number` + min/max/step → slider with numeric input. `enum` → select. `boolean` → switch.
`x-group` → sections, `x-live` → editable while running. The frontend doesn't need to change when
a parameter is added on the backend.

## 9. 3D scenes (guidelines)

- Low-poly geometry from primitives (cylinders, spheres, boxes), PBR materials, one environment map, soft shadows only on desktop.
- Physical scale: 1 unit = 1 m, so `L` maps straight to rod length.
- `<Canvas frameloop="always">` only while a run is active. Otherwise `"demand"`, which saves battery on laptops.
- Each scene has a **2D fallback** (SVG) chosen automatically if WebGL 2 is missing or FPS < 25 for 3 s.
- Thermal chamber: color of heater = temperature (blue → red), animated fan, a "heat flow" particle effect, and a real photo of the bench as a toggle when in hardware mode (webcam stream is a "Could").

## 10. i18n, accessibility, responsive

- i18next namespaces: `common`, `workspace`, `teacher`, `admin`, `twins.<key>`. Keys only, no inline strings (lint rule).
- Kazakh uses Cyrillic (current standard). Latin script support is a config switch for later.
- Units and numbers: `Intl.NumberFormat` with the user's locale (decimal comma for RU/KZ).
- Keyboard: every control reachable by Tab. Sliders support arrows / PageUp/PageDown. Space starts and stops the run.
- Charts: every chart has a "Download CSV" action and an accessible summary (latest values, metrics).
- Layout: ≥ 1280 px three columns. 768–1279 px controls move into a bottom sheet and tasks into a tab. < 768 px "view only + tasks" (labs are meant for laptop/desktop).
- Light and dark themes from CSS variables.

## 11. Folder structure

```
frontend/src/
├── app/            router, providers, layouts per role, auth guard
├── api/            generated OpenAPI types, fetch client, query hooks per resource
├── stores/         authStore, liveStore, twinStore, uiStore
├── realtime/       ws client, protocol types, ring buffer, interpolation
├── features/
│   ├── workspace/  TaskPanel, ControlPanel, SchemaForm, LiveChart, TwinViewport, MetricsPanel
│   ├── tutor/      TutorDrawer, sse client, ProposalCard, Citation
│   ├── dashboard/
│   ├── courses/
│   ├── labEditor/
│   ├── review/
│   ├── analytics/
│   └── admin/
├── twins/          registry.ts, types.ts, pendulum/, dcMotor/, thermal/
├── components/ui/  Button, Slider, Tabs, Dialog, Table, Badge … (Radix + Tailwind)
├── i18n/           ru.json, kk.json, en.json (+ per-namespace files)
└── lib/            format (units, numbers), markdown, math
```

## 12. Testing

| Level | Tool | What |
|-------|------|------|
| Unit | Vitest | Ring buffer, interpolation, SchemaForm generation, protocol parsing, unit formatting |
| Component | Testing Library | TaskView answer types, ProposalCard apply flow, ControlPanel locked params |
| E2E | Playwright | Login → open lab → run → change param → submit → see results. Teacher: create lab with mocked AI → publish → assign |
| Visual / perf | Playwright + `performance.now()` probes | FPS of workspace with 3 signals over 5 min. Bundle size budget (workspace chunk < 900 KB gz incl. three.js) |

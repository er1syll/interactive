# 05 — Digital Twin Catalog

Three twins cover three courses and three DT maturity levels. Each one is a
`TwinModel` class in the engine ([03 §5](03_architecture.md)) + a 3D scene on the frontend
([07](07_frontend.md)). All models are first derived and validated in Jupyter
(`notebooks/`) against analytic solutions. Those plots go straight into the thesis.

| # | Twin | Course | Level | Physics step | Stream |
|---|------|--------|-------|--------------|--------|
| T1 | Damped pendulum | Physics I (Mechanics) | Digital Model | 1 ms | 30 fps |
| T2 | DC motor + PID speed control | Control Theory (ТАУ), Electric Drives | Digital Model | 0.1 ms | 30 fps |
| T3 | Thermal chamber | Heat Transfer, Control Theory | **Digital Twin** (ESP32 bench) | 50 ms | 2–10 fps (×N speed) |

Solver: classic RK4, fixed step. For stiff cases (T2 with small inductance) the step is small
enough at 0.1 ms. `scipy.integrate.solve_ivp` (RK45 / LSODA) is used only offline for
validation and calibration.

---

## T1 — Damped pendulum

**Learning goals:** period vs. length and gravity; small-angle approximation and where it
breaks; energy conservation and damping losses; phase portrait.

### Model
State $x = [\theta,\ \omega]$:

$$\dot\theta = \omega,\qquad \dot\omega = -\frac{g}{L}\sin\theta - \frac{b}{mL^2}\,\omega$$

Outputs: $\theta$, $\omega$, $E_k = \tfrac12 m L^2\omega^2$, $E_p = mgL(1-\cos\theta)$, $E = E_k + E_p$.

Small-angle period: $T_0 = 2\pi\sqrt{L/g}$. Exact (undamped) period for amplitude $\theta_0$:
$T = \dfrac{4}{\omega_0} K\!\left(\sin\tfrac{\theta_0}{2}\right)$, where $K$ is the complete elliptic integral.
The engine validates against this.

### Parameters
| Param | Unit | Range | Default | Live |
|-------|------|-------|---------|------|
| `L` length | m | 0.1 – 2.0 | 1.0 | no |
| `m` mass | kg | 0.1 – 5.0 | 1.0 | no |
| `b` damping | N·m·s | 0 – 0.5 | 0.02 | yes |
| `g` gravity | m/s² | Moon 1.62 / Mars 3.71 / Earth 9.81 / Jupiter 24.79 | 9.81 | no |
| `theta0` initial angle | deg | −170 – 170 | 10 | no |

**Inputs:** "kick" impulse (adds Δω).
**Metrics:** measured period (zero-crossing average), amplitude decay ratio per cycle, energy loss %, logarithmic decrement $\delta$.
**`answers_env`:** `T0 = 2*pi*sqrt(L/g)`, `T_exact`, `delta = b/(2 m L^2) * T`.

### Lab scenarios
1. Measure the period for 3 lengths, compare with $T_0$ (numeric tasks, 2 % tolerance).
2. Increase $\theta_0$ to 60°, 90°, 150°: by how much does $T$ grow? (observation + text).
3. Turn on damping: find the logarithmic decrement from the chart (observation task: student marks two peaks).
4. "Pendulum on Mars": predict, then verify.

### 3D scene
A pivot, a rod (length scales with `L`), a sphere (size scales with `m`), and a fading
trajectory trail. Overlays: angle arc, velocity vector (toggle), energy bar (Ek/Ep).
Second view: phase portrait (θ, ω) drawn live.

---

## T2 — DC motor with PID speed control

**Learning goals:** first/second-order dynamics; effect of P, I, D terms; overshoot,
rise/settling time, steady-state error; disturbance rejection; actuator saturation and
integral windup.

### Plant model
State $x = [\omega,\ i]$ (armature-controlled DC motor):

$$J\dot\omega = K_t\, i - b\,\omega - T_L,\qquad L_a \dot i = V - R\,i - K_e\,\omega$$

Transfer function (for the theory panel and for checking answers):

$$G(s) = \frac{\Omega(s)}{V(s)} = \frac{K}{(Js + b)(L_a s + R) + K^2}$$

### Controller (inside the twin, runs every step)
$$e = \omega_{ref} - \omega,\quad V = \mathrm{sat}_{\pm V_{max}}\!\left(K_p e + K_i\!\int e\,dt + K_d \frac{de}{dt}\right)$$

with a filtered derivative ($N = 100$) and optional anti-windup (clamping). Students can
switch controller type: `open-loop` / `P` / `PI` / `PID`.

### Parameters
Defaults follow the well-known textbook DC motor example (J = 0.01, b = 0.1, K = 0.01, R = 1, L = 0.5).
| Param | Unit | Range | Default | Live |
|-------|------|-------|---------|------|
| `J` inertia | kg·m² | 0.001 – 0.1 | 0.01 | no |
| `b` friction | N·m·s | 0.01 – 0.5 | 0.1 | no |
| `K` motor constant ($K_t = K_e$) | N·m/A | 0.005 – 0.1 | 0.01 | no |
| `R` resistance | Ω | 0.5 – 5 | 1 | no |
| `La` inductance | H | 0.01 – 1 | 0.5 | no |
| `Vmax` supply limit | V | 5 – 200 | 200 (≈ unsaturated, as in the textbook) | no |
| `Kp`, `Ki`, `Kd` | — | 0 – 500 / 0 – 500 / 0 – 50 | 100 / 200 / 10 | **yes** |
| `anti_windup` | bool | — | true | yes |

**Inputs (live):** `omega_ref` setpoint (rad/s), `T_load` disturbance torque (step/pulse button).
**Signals:** ω, ω_ref, i, V, e, (P, I, D terms separately, as a toggle).
**Metrics:** rise time (10–90 %), overshoot %, settling time (2 %), steady-state error, IAE, peak current.
**`answers_env`:** DC gain, open-loop poles, closed-loop step metrics computed by simulating the variant offline (exact reference values for grading).

### Lab scenarios
1. Open-loop step: find the time constant and DC gain (numeric).
2. P only: show steady-state error, compute it from theory, compare (numeric + text).
3. Tune PID to reach overshoot < 5 %, settling < 2 s, steady-state error < 1 % (**goal-based task**: auto-checked from run metrics).
4. Apply load torque: compare PI vs. PID disturbance rejection.
5. Lower `Vmax` to 12 V and turn off anti-windup: explain the slow, oscillating response (text, rubric).

### 3D scene
Motor body, rotating shaft with a disk (speed shown by rotation + motion blur), load arm
that tilts when `T_load` is applied, voltage/current gauges. Side panel: block diagram of
the loop. Active blocks light up and live values are shown on the wires.

---

## T3 — Thermal chamber (physical twin)

**Learning goals:** first-order systems and the time constant; heat balance; system
identification from experimental data; on/off vs. PID temperature control; **model vs.
reality** (why the twin differs, calibration, noise).

### Model
Two-node lumped model (heater mass + chamber air), which fits real data much better
than one node:

$$C_h \dot T_h = P_{max}\,u - \frac{T_h - T_c}{R_{hc}}$$
$$C_c \dot T_c = \frac{T_h - T_c}{R_{hc}} - \frac{T_c - T_{amb}}{R_{ca}(f)}$$

- $u \in [0,1]$: heater PWM duty
- $f \in \{0,1\}$: fan on/off (disturbance). The fan lowers the loss resistance: $R_{ca}(1) = R_{ca}/k_f$
- Measured output: $T_c$ (DS18B20 sits in the chamber air)

A simplified first-order version ($C\dot T = P u - (T - T_{amb})/R$, $\tau = RC$) is shown
to students in the theory panel for the identification task.

### Parameters
| Param | Unit | Typical (to be calibrated) | Live |
|-------|------|----------------------------|------|
| `P_max` heater power | W | 10–20 | no |
| `C_h`, `C_c` heat capacities | J/K | 20–80, 100–400 | no |
| `R_hc`, `R_ca` thermal resistances | K/W | 0.5–3, 2–8 | no |
| `k_f` fan factor | — | 1.5–3 | no |
| `T_amb` ambient | °C | measured at start | no |
| controller `on_off` (hysteresis) or `PID` gains | — | — | yes |

**Inputs (live):** `T_set` (25–60 °C), manual duty (open-loop mode), fan on/off.
**Signals:** T_dev (measured), T_sim (twin), residual, duty, T_set, fan.
**Metrics:** identified τ and gain from step response, overshoot, steady-state error, energy used (Wh).

### Modes
| Mode | What runs | Use |
|------|-----------|-----|
| Simulation | Twin only (calibrated params of bench #1) | Homework, anytime |
| Hardware (HIL) | Real bench + twin in parallel, same inputs | Lab hours, shows model vs. reality |
| Replay | Recorded real run vs. re-simulated twin | Identification exercises |

### Calibration (parameter identification)
1. Record an open-loop step: duty 0 → 100 % for 15–20 min (the "calibration run"), fan off then on.
2. Fit $\{C_h, C_c, R_{hc}, R_{ca}, k_f\}$ with `scipy.optimize.least_squares`, minimizing $\sum (T_{c,meas} - T_{c,sim})^2$.
3. Store in `calibrations` + `devices.calibrated_params`. Report RMSE and R² (target RMSE < 1 °C).
4. Re-calibrate when the residual drifts over a week (sensor aging, room temperature). This is a DT lifecycle property worth showing in the thesis.

### Anomaly detection (online, HIL)
Residual $r_t = T_{dev} - T_{sim}$:
- **z-score:** rolling mean/std of $r$ over 60 s, flag if $|z| > 3$ for 5 s.
- **CUSUM:** catches slow drift (e.g. box lid opened, insulation changed).
- **Rule checks:** sensor value frozen (same reading 30 s with heater on), impossible rate (> 5 °C/s), sensor disconnected (−127 °C from DS18B20).

Demo scenarios for the defense: open the lid (drift), unplug the fan (gain change), hold
the sensor (spike).

### Hardware bench

**Bill of materials**
| Part | Qty | ≈ Price |
|------|-----|---------|
| ESP32 DevKit v1 | 1 | $5–7 |
| DS18B20 waterproof sensor + 4.7 kΩ resistor | 1 (+1 spare) | $2–3 |
| 12 V PTC heater, **low-temperature type (~70–80 °C rated)**, ~10–20 W | 1 | $3–5 |
| Logic-level MOSFET module (IRLZ44N or similar) | 2 (heater, fan) | $2–3 |
| 12 V 2 A power supply | 1 | $5–7 |
| 5/12 V small fan | 1 | $2 |
| Insulated box (foam/plastic food container), wires, terminal blocks | — | $5 |
| Optional: 0.96" OLED for local readout | 1 | $3 |
| **Total** | | **≈ $25–35** |

**Wiring:** DS18B20 data → GPIO4 (4.7 kΩ pull-up). Heater MOSFET gate → GPIO25 (PWM, 1 kHz).
Fan MOSFET gate → GPIO26. Common ground between ESP32 and the 12 V supply.

**Firmware behavior**
```
setup: Wi-Fi → MQTT (TLS) with LWT  twinlab/dev/{id}/status = "offline" (retained)
       publish status "online" (retained)
loop every 500 ms:
    T = read DS18B20
    if T > 70 °C or T == −127 (sensor error): duty = 0, fan = on, publish alarm
    if now − last_cmd_time > 10 s: duty = 0           # watchdog: server lost
    apply PWM(duty), fan
    publish telemetry {seq, ts, T, duty, fan, rssi}
on message cmd: validate (0 ≤ duty ≤ 1), store, ack {seq}
```
Safety is layered. Server limits come first, then firmware limits, then the PTC heater:
a PTC element self-limits near its switching (Curie) temperature, so pick a ~70–80 °C type.

**Device emulator** (`emulator/`): a Python script that runs the same two-node model with
noise (σ = 0.06 °C, DS18B20-like 0.0625 °C quantization), speaks the same MQTT topics, and
can simulate faults. Used in CI, in development without hardware, and as a backup if the
bench fails before the demo.

---

## Adding a new twin (extension guide)

1. `engine/models/<key>.py`: implement `TwinModel` (schema, derivatives, outputs, metrics, answers_env).
2. Unit test: compare with an analytic or `solve_ivp` reference (error < 0.5 %).
3. `frontend/src/twins/<key>/Scene.tsx`: 3D scene that reads the latest frame from the store.
4. Register: `frontend/src/twins/registry.ts` + a seed row in `twin_models`.
5. Write one demo lab (tasks + variant rules).

**Backlog twins** (could be added after the defense or by future students): RLC circuit
(Electrical Engineering), water tank level control (ТАУ), projectile with air drag
(Physics), conveyor/robot arm kinematics (Mechatronics), network packet flow (Computer
Networks).

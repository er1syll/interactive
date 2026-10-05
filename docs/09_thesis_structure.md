# 09 — Thesis Structure & Evaluation Plan

The chapter outline is in Russian, so it can go straight into the explanatory note
(пояснительная записка). Notes are in English. Check the department's template
(title page, задание, normcontrol rules, required sections such as economics / БЖД) and adjust.

## 1. Outline of the explanatory note

**Тема:** Проектирование лаборатории интерактивных цифровых двойников для изучения университетских курсов на основе технологий ИИ и ЦД

```
Титульный лист · Задание на дипломный проект
Аннотация (рус / қаз / eng)
Содержание
Термины, определения и сокращения          ← glossary from README

ВВЕДЕНИЕ                                                   (3–4 стр.)
  Актуальность · Цель · Задачи · Объект и предмет исследования
  Методы · Научная новизна · Практическая значимость · Апробация · Структура работы

1 АНАЛИЗ ПРЕДМЕТНОЙ ОБЛАСТИ                               (15–20 стр.)
  1.1 Концепция цифрового двойника: история, определения, классификация (DM / DS / DT)
  1.2 Архитектуры и стандарты цифровых двойников (5-уровневая модель, ISO 23247)
  1.3 Виртуальные и удалённые лаборатории в инженерном образовании
  1.4 Технологии ИИ в образовании: интеллектуальные обучающие системы,
      LLM-тьюторы, RAG, моделирование знаний (BKT)
  1.5 Обзор и сравнение аналогов
  1.6 Постановка задачи
  Выводы по главе 1

2 ПРОЕКТИРОВАНИЕ СИСТЕМЫ                                  (20–25 стр.)
  2.1 Функциональные и нефункциональные требования
  2.2 UML-моделирование: диаграмма вариантов использования, последовательностей,
      состояний, деятельности
  2.3 Архитектура системы (компоненты, уровни ЦД, развёртывание)
  2.4 Проектирование базы данных (ER-диаграмма, временные ряды, векторный поиск)
  2.5 Математические модели цифровых двойников (маятник, ДПТ + ПИД, термокамера)
  2.6 Проектирование модулей ИИ (тьютор, генерация, оценивание, BKT, аномалии)
  2.7 Проектирование пользовательского интерфейса
  Выводы по главе 2

3 РЕАЛИЗАЦИЯ                                              (20–25 стр.)
  3.1 Выбор технологий и средств разработки
  3.2 Движок цифровых двойников реального времени
  3.3 Реализация двойников и их валидация
  3.4 Режим реальных данных: импорт измерений (phyphox, лаборатория), калибровка двойника, невязки
  3.5 Реализация ИИ-тьютора и RAG-конвейера
  3.6 Генерация лабораторных работ и автоматическое оценивание
  3.7 Адаптивное обучение и аналитика преподавателя
  3.8 Клиентская часть: рабочее пространство, 3D-визуализация, графики реального времени
  3.9 Развёртывание и CI/CD
  Выводы по главе 3

4 ТЕСТИРОВАНИЕ И АПРОБАЦИЯ                                (10–15 стр.)
  4.1 Функциональное и интеграционное тестирование
  4.2 Нагрузочное тестирование
  4.3 Валидация моделей: двойник vs аналитическое решение, двойник vs реальные измерения (калибровка)
  4.4 Оценка модулей ИИ (RAG, тьютор, оценивание, обнаружение аномалий)
  4.5 Педагогический эксперимент и оценка удобства (SUS)
  Выводы по главе 4

5 ЭКОНОМИЧЕСКОЕ ОБОСНОВАНИЕ                               (if required, 5–8 стр.)
6 БЕЗОПАСНОСТЬ ЖИЗНЕДЕЯТЕЛЬНОСТИ / ОХРАНА ТРУДА          (if required, 5–8 стр.)

ЗАКЛЮЧЕНИЕ                                                (2–3 стр.)
СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ                          (30–50 источников)
ПРИЛОЖЕНИЯ
  А  Листинги ключевых модулей (TwinModel, движок, BKT, инструменты тьютора)
  Б  Полная схема базы данных
  В  Руководство пользователя (студент, преподаватель, администратор)
  Г  Протоколы тестирования
  Д  Материалы педагогического эксперимента (тесты, анкета SUS, согласие)
```

### Which design doc feeds which section

| Thesis section | Source |
|----------------|--------|
| Введение, 1.6 | README, [01 §1](01_pm.md) |
| 1.1–1.2 | README glossary, [03 §2](03_architecture.md) |
| 1.5 | §3 below |
| 2.1–2.2 | [02](02_requirements.md), sequence/state diagrams in [03](03_architecture.md) |
| 2.3 | [03](03_architecture.md) |
| 2.4 | [04](04_erd.md) |
| 2.5 | [05](05_digital_twins.md) |
| 2.6 | [06](06_ai_modules.md) |
| 2.7 | [07](07_frontend.md) |
| 3.x | Code + [08](08_backend_api.md) + screenshots |
| 4.x | §4–5 below, [06 §8](06_ai_modules.md) |
| 5 | [01 §8](01_pm.md) |

## 2. Введение: draft statements

**Актуальность.** Laboratory work is the core of engineering education, but physical labs
are expensive, have few seats and short hours, and wear out. Simulations are cheap but lose
the link to reality. Digital twins combine both. AI makes individual support possible at
scale. There are few platforms that combine digital twins, a physical-to-digital link and an
AI tutor that knows the course, especially ones in Russian and Kazakh.

**Цель.** Design and develop a digital-twin laboratory that makes studying university
courses more effective by using AI technologies.

**Задачи.**
1. Analyze digital-twin concepts, AI-in-education methods and existing virtual-lab platforms.
2. Define requirements and design the architecture, database and interface.
3. Build mathematical models and a real-time engine for digital twins of laboratory setups.
4. Compare the twins with real measurements: import of experimental data (phone sensors, the
   physical lab), parameter calibration and residual analysis, without custom hardware.
5. Develop AI modules: tutor, lab generation, grading, knowledge tracing, anomaly detection.
6. Test the system and evaluate it in a pilot with students.

**Объект:** the process of laboratory training in university engineering courses.
**Предмет:** methods and tools for building an AI-supported digital-twin laboratory.

**Научная новизна** (bachelor level, keep modest):
1. A unified architecture of an educational DT laboratory in which live simulation and imported
   real measurements share one model interface, one data model (telemetry from `sim` and `device`)
   and one analysis pipeline (calibration, residuals).
2. A state-aware AI-tutor approach. The LLM gets the live state of the student's twin and
   course materials (RAG), acts through confirmed tools (proposing experiments), and has
   controlled answer leakage.
3. Generation of individual lab variants where the LLM writes the tasks and the twin model
   computes the reference answers (symbolic validation), which removes LLM numerical errors from grading.
4. Using the twin-vs-reality residual (calibration and anomaly detection) as a teaching tool,
   not only as a monitoring function.

**Практическая значимость.** 24/7 access to lab work, individual variants, less load on
teachers (auto-checks, AI drafts), no special hardware (real data come from the students' own
phones via phyphox, or from the existing physical lab). Can be extended to
other courses by adding twins. Pilot at the department (attach an act of implementation —
акт внедрения — if the department provides one).

## 3. Analog comparison (for 1.5)

| Criterion | PhET | Labster | Go-Lab | MATLAB / Simulink Online | Industrial DT platforms (Azure DT, AWS IoT TwinMaker, Siemens) | **TwinLab** |
|-----------|------|---------|--------|--------------------------|------------------------|-------------|
| Interactive simulations | + | + | + | + | ± | + |
| Link to real data (DT / digital shadow) | − | − | + (remote labs) | ± (with toolboxes) | + | ± (import of real measurements, no live device link) |
| Built for university lab workflow (tasks, variants, grading) | − | + | ± | − | − | + |
| AI tutor using course materials | − | ± | − | − | − | + |
| Tutor aware of live simulation state | − | − | − | − | − | + |
| Adaptive learning (mastery model) | − | ± | − | − | − | + |
| Teacher can author labs | − | ± | + | + | − | + (with AI) |
| RU / KZ interface | ± | − | ± | ± | − | + |
| Cost for university | free | paid | free | paid license | paid, cloud | open / self-hosted |

Check each cell against the vendors' current documentation before submitting. Products change,
so a row with a source and date is stronger in front of the commission.

## 4. Testing plan (Chapter 4)

| Type | Tool | Scope | Output for thesis |
|------|------|-------|-------------------|
| Unit | pytest, Vitest | Models (vs analytic), solver, grading, BKT, expression validation, ring buffer | Coverage report, table of test cases |
| Integration | pytest + testcontainers (Postgres, Redis) | API + engine + WS flow, measurement import + calibration job | Test protocol |
| E2E | Playwright | Student lab flow, teacher authoring flow | Screenshots, pass/fail table |
| Load | Locust (REST + WS) | 10 / 25 / 50 / 100 concurrent runs | Latency p50/p95, tick lag, CPU/RAM chart |
| Model validation | Jupyter | T1 vs elliptic-integral period and vs phone-pendulum recordings. T2 vs transfer-function step response. T3 vs published heating curves | Error tables + overlay plots |
| AI evaluation | Scripts + teacher ratings | See [06 §8](06_ai_modules.md) | Metric tables |
| Usability | SUS questionnaire + 5 think-aloud sessions | Students and teachers | SUS score, list of issues fixed |

## 5. Pedagogical experiment (4.5)

**Design:** quasi-experiment, two comparable groups of the same course (e.g. 20–30 students each).

| | Control group | Experimental group |
|---|---|---|
| Lab topic | Same 2 labs (pendulum period; PID tuning) | Same |
| Tools | Usual method: lab manual + existing simulation / calculation | TwinLab with tutor in `hints` mode |
| Time | Same | Same |

**Procedure**
1. Pre-test: 10–12 concept questions (oscillations, P/PI/PID effects), same for both groups.
2. Two lab sessions.
3. Post-test: parallel version of the pre-test.
4. Experimental group: SUS + 6 Likert questions about the tutor and twin + 2 open questions.
5. Collect logs: time on task, runs per task, tutor messages, mastery.

**Analysis**
- Normalized gain per student: $g = \dfrac{post - pre}{100 - pre}$ (Hake, 1998).
- Compare groups with Mann–Whitney U (small samples, no normality assumption). Report effect size (Cliff's δ or r).
- Correlation of tutor use / number of runs with gain (Spearman).
- SUS score with its adjective scale (≥ 68 is above average).

**Ethics:** informed consent, participation does not affect grades, data anonymized (student
ids replaced by codes in the thesis).

**Threats to validity** (write them down, the commission likes this): different teachers,
novelty effect, small sample, self-selection. Mitigate with the same teacher, the same
time slot and the same tests.

## 6. Economic section (if required)

| Item | How to estimate |
|------|-----------------|
| Development labor | Hours from the Gantt plan × junior developer rate in KZ |
| Hardware | None: real data come from phones the students already have (phyphox) or the existing physical lab |
| Infrastructure | VPS / university server, domain |
| AI operating cost | Tokens per tutor message × messages per student per semester × students (use logged usage from the pilot) |
| Comparison | Cost of equipping a physical lab room with N benches, or licensing a commercial virtual-lab platform, vs TwinLab |
| Effect | Teacher hours saved on checking (auto-grading share × time per report), more lab access hours |

## 7. Safety section (if required)

No custom hardware, so the section covers workplace ergonomics for computer labs (screen time,
lighting), fire safety of the lab room, and the phone-pendulum recordings (secure the phone with
a strong string over a soft surface, small amplitudes).

## 8. Defense presentation (12–15 slides, ~10 minutes)

1. Title, author, supervisor
2. Problem and relevance (physical lab limits → DT + AI)
3. Goal and tasks
4. Analogs and the gap (comparison table, condensed)
5. Architecture (5-layer DT + components)
6. Twin models (3 twins, equations, DT levels)
7. Real data: a phone-pendulum recording vs the calibrated twin (photo + overlay chart)
8. AI tutor: how it uses twin state + RAG (sequence diagram, screenshot)
9. AI authoring + grading (model computes numbers, LLM writes text)
10. Adaptive learning (BKT, dashboard)
11. **Live demo** (2–3 min) or recorded video as backup
12. Results: performance, model accuracy, AI metrics
13. Pilot results: learning gain, SUS
14. Conclusion and future work
15. Thank you / questions

## 9. Starting reading list

Verify every entry and format it per GOST 7.1-2003 / the department's rules.

- Grieves M., Vickers J. Digital Twin: Mitigating Unpredictable, Undesirable Emergent Behavior in Complex Systems // Transdisciplinary Perspectives on Complex Systems. Springer, 2017.
- Kritzinger W. et al. Digital Twin in manufacturing: A categorical literature review and classification // IFAC-PapersOnLine. 2018. Vol. 51, No. 11.
- Tao F. et al. Digital Twin in Industry: State-of-the-Art // IEEE Transactions on Industrial Informatics. 2019.
- Fuller A. et al. Digital Twin: Enabling Technologies, Challenges and Open Research // IEEE Access. 2020.
- ISO 23247-1:2021. Automation systems and integration — Digital twin framework for manufacturing.
- Wieman C. E., Adams W. K., Perkins K. K. PhET: Simulations That Enhance Learning // Science. 2008. Vol. 322.
- de Jong T., Sotiriou S., Gillet D. Innovations in STEM education: the Go-Lab federation of online labs // Smart Learning Environments. 2014.
- Corbett A. T., Anderson J. R. Knowledge tracing: Modeling the acquisition of procedural knowledge // User Modeling and User-Adapted Interaction. 1994.
- Lewis P. et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks // NeurIPS. 2020.
- Kasneci E. et al. ChatGPT for good? On opportunities and challenges of large language models for education // Learning and Individual Differences. 2023.
- Chen J. et al. BGE M3-Embedding: Multi-Lingual, Multi-Functionality, Multi-Granularity Text Embeddings Through Self-Knowledge Distillation. arXiv:2402.03216, 2024.
- Liu F. T., Ting K. M., Zhou Z.-H. Isolation Forest // IEEE ICDM. 2008.
- Page E. S. Continuous Inspection Schemes // Biometrika. 1954. (CUSUM)
- Åström K. J., Murray R. M. Feedback Systems: An Introduction for Scientists and Engineers. Princeton University Press, 2008.
- Hake R. R. Interactive-engagement versus traditional methods: A six-thousand-student survey of mechanics test data for introductory physics courses // American Journal of Physics. 1998. Vol. 66.
- Brooke J. SUS: A "quick and dirty" usability scale // Usability Evaluation in Industry. 1996.
- Add 10–20 recent (2022–2026) papers on "digital twin education", "virtual laboratory", "LLM tutor" from Scopus / IEEE Xplore / Google Scholar, plus Russian/Kazakh-language sources (e.g. eLibrary, CyberLeninka).

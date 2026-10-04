import math
import uuid

import pytest
from twinlab_engine.models.pendulum import Pendulum, exact_period

from app.assessment.grading import (
    GRADING_ERROR,
    MIN_ABS_TOLERANCE,
    answer_env,
    grade,
    grade_task,
    within_tolerance,
)
from app.models import LabTask
from app.models.enums import TaskType

PARAMS = {"L": 1.2, "theta0": 8.0, "b": 0.0}
FULL = Pendulum.validate_params(PARAMS)
T0 = 2 * math.pi * math.sqrt(FULL["L"] / FULL["g"])


def numeric(expr, tolerance_pct=2.0, points=3.0, order=1):
    return LabTask(
        id=uuid.uuid4(),
        order_index=order,
        type=TaskType.NUMERIC,
        prompt_md="",
        answer_expr=expr,
        tolerance_pct=tolerance_pct,
        points=points,
    )


def choice(correct, points=2.0, order=4):
    return LabTask(
        id=uuid.uuid4(),
        order_index=order,
        type=TaskType.CHOICE,
        prompt_md="",
        choices=["a", "b", "c"],
        correct_choice=correct,
        points=points,
    )


@pytest.fixture
def env():
    return answer_env(Pendulum, PARAMS)


def test_env_has_full_params_and_twin_helpers(env):
    assert env["L"] == 1.2 and env["g"] == FULL["g"] and env["m"] == FULL["m"]
    assert env["T0"] == pytest.approx(T0)
    assert env["T_exact"] == pytest.approx(exact_period(1.2, FULL["g"], 8.0))
    assert env["T_exact_at"](90) == pytest.approx(exact_period(1.2, FULL["g"], 90))


@pytest.mark.parametrize(
    ("answer", "correct"),
    [
        (T0, True),
        (T0 * 1.02, True),  # exactly on the +2 % edge
        (T0 * 0.98, True),  # and on the -2 % edge
        (T0 * 1.0201, False),
        (T0 * 0.9799, False),
        (-T0, False),
    ],
)
def test_numeric_tolerance_edges(env, answer, correct):
    result = grade_task(numeric("2*pi*sqrt(L/g)"), answer, env)
    assert result.is_correct is correct
    assert result.score == (3.0 if correct else 0.0)
    assert result.expected == {
        "value": pytest.approx(T0),
        "tolerance": pytest.approx(T0 * 0.02),
        "tolerance_pct": 2.0,
    }


def test_integer_answer_counts_as_a_number(env):
    task = numeric("L", tolerance_pct=0)
    assert grade_task(task, 1.2, env).is_correct
    assert not grade_task(numeric("m"), 2, env).is_correct  # m = 1 kg
    assert grade_task(numeric("m"), 1, env).is_correct


def test_expression_with_answers_env_helper(env):
    task = numeric("100*(T_exact_at(90)/T0 - 1)", tolerance_pct=5)
    expected = 100 * (exact_period(1.2, FULL["g"], 90) / T0 - 1)  # about 18 %
    assert grade_task(task, expected * 1.04, env).is_correct
    assert not grade_task(task, expected * 1.06, env).is_correct
    assert not grade_task(task, 0.0, env).is_correct  # "the formula still works" is wrong


def test_zero_expected_value_uses_an_absolute_floor(env):
    task = numeric("b", tolerance_pct=5)  # b = 0 in this lab: 5 % of 0 is nothing
    assert grade_task(task, 0.0, env).is_correct
    assert grade_task(task, MIN_ABS_TOLERANCE / 2, env).is_correct
    assert not grade_task(task, 0.001, env).is_correct
    assert within_tolerance(0.0, 0.0, 0)


def test_missing_tolerance_defaults_to_one_percent(env):
    task = numeric("L", tolerance_pct=None)
    assert grade_task(task, 1.2 * 1.009, env).is_correct
    assert not grade_task(task, 1.2 * 1.011, env).is_correct


def test_missing_answers_score_zero(env):
    numeric_result = grade_task(numeric("T0"), None, env)
    choice_result = grade_task(choice(2), None, env)
    assert numeric_result.is_correct is False and numeric_result.score == 0
    assert numeric_result.expected is not None  # the teacher still sees the target
    assert choice_result.is_correct is False and choice_result.score == 0


@pytest.mark.parametrize(("answer", "correct"), [(2, True), (0, False), (1, False)])
def test_choice_exact_match(env, answer, correct):
    result = grade_task(choice(2), answer, env)
    assert result.is_correct is correct
    assert result.score == (2.0 if correct else 0.0)
    assert result.expected == {"choice": 2}


def test_text_task_waits_for_the_teacher(env):
    task = LabTask(id=uuid.uuid4(), order_index=5, type=TaskType.TEXT, prompt_md="", points=4)
    result = grade_task(task, "The period grows with amplitude.", env)
    assert result.is_correct is None and result.score == 0 and result.expected is None


def test_broken_expression_is_left_to_the_teacher(env):
    result = grade_task(numeric("unknown_name * 2"), 1.0, env)
    assert result.is_correct is None
    assert result.feedback == GRADING_ERROR


def test_grade_follows_task_order_and_variant():
    tasks = [choice(2, order=2), numeric("L", tolerance_pct=0, order=1)]
    results = grade(Pendulum, {"L": 0.7}, tasks, {str(tasks[1].id): 0.7, str(tasks[0].id): 2})
    assert [r.task_id for r in results] == [tasks[1].id, tasks[0].id]
    assert all(r.is_correct for r in results)
    # The same answer is wrong for a student whose variant has another L.
    other = grade(Pendulum, {"L": 1.5}, tasks, {str(tasks[1].id): 0.7})
    assert other[0].is_correct is False

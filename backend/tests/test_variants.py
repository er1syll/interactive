import uuid

import pytest
import yaml
from twinlab_engine.models.pendulum import Pendulum

from app.labs.rules import parse_variant_rules
from app.labs.variants import build_variant, generate_params, variant_seed
from app.seed import DATA_DIR

LAB1 = yaml.safe_load((DATA_DIR / "labs" / "pendulum_period.yaml").read_text(encoding="utf-8"))
RULES = LAB1["lab"]["variant_rules"]
FIXED = LAB1["lab"]["fixed_params"]
L_GRID = {round(0.5 + 0.1 * k, 1) for k in range(11)}


def variant(student_id: uuid.UUID, assignment_id: uuid.UUID | None = None) -> dict[str, float]:
    assignment_id = assignment_id or uuid.UUID(int=1)
    params, _ = build_variant(Pendulum, RULES, FIXED, assignment_id, student_id)
    return params


def test_seed_is_stable_and_fits_bigint():
    a, s = uuid.uuid4(), uuid.uuid4()
    assert variant_seed(a, s) == variant_seed(a, s)
    assert 0 <= variant_seed(a, s) < 2**63
    assert variant_seed(a, s) != variant_seed(s, a)


def test_same_student_same_assignment_same_values():
    student = uuid.uuid4()
    assert variant(student) == variant(student)


def test_values_follow_the_rules():
    for _ in range(200):
        params = variant(uuid.uuid4())
        assert params["L"] in L_GRID
        assert params["theta0"] in {5.0, 8.0, 10.0}
        assert params["b"] == 0.0  # fixed by the lab
        assert params["g"] == 9.81  # twin default, locked
        assert params["m"] == 1.0  # twin default, not varied
        assert Pendulum.validate_params(params) == params


def test_students_get_spread_out_values():
    variants = [variant(uuid.uuid4()) for _ in range(400)]
    assert {v["L"] for v in variants} == L_GRID
    assert {v["theta0"] for v in variants} == {5.0, 8.0, 10.0}


def test_other_assignment_gives_independent_values():
    student = uuid.uuid4()
    results = {tuple(variant(student, uuid.uuid4()).values()) for _ in range(30)}
    assert len(results) > 1


def test_free_range_is_rounded_and_inside():
    rules = parse_variant_rules({"b": {"min": 0.01, "max": 0.05}}, Pendulum)
    base = Pendulum.validate_params()
    for seed in range(100):
        value = generate_params(rules, base, seed)["b"]
        assert 0.01 <= value <= 0.05
        assert value == round(value, 4)


@pytest.mark.parametrize("step", [0.1, 0.05, 0.25])
def test_stepped_range_has_no_float_noise(step):
    rules = parse_variant_rules({"L": {"min": 0.5, "max": 1.5, "step": step}}, Pendulum)
    base = Pendulum.validate_params()
    for seed in range(100):
        value = generate_params(rules, base, seed)["L"]
        assert value == round(value, 2)
        assert 0.5 <= value <= 1.5

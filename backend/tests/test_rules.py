import pytest
from twinlab_engine.models.pendulum import Pendulum

from app.labs.rules import ChoiceRule, RangeRule, VariantRulesError, parse_variant_rules

LAB1_RULES = {
    "L": {"min": 0.5, "max": 1.5, "step": 0.1},
    "theta0": {"choices": [5, 8, 10]},
    "locked": ["L", "g"],
}


def test_parses_lab1_rules():
    rules = parse_variant_rules(LAB1_RULES, Pendulum)
    assert rules.params["L"] == RangeRule(min=0.5, max=1.5, step=0.1)
    assert rules.params["theta0"] == ChoiceRule(choices=[5, 8, 10])
    assert rules.locked == ["L", "g"]


def test_to_json_round_trips():
    rules = parse_variant_rules(LAB1_RULES, Pendulum)
    assert parse_variant_rules(rules.to_json(), Pendulum) == rules


def test_empty_rules_are_fine():
    rules = parse_variant_rules({}, Pendulum)
    assert rules.params == {}
    assert rules.locked == []


@pytest.mark.parametrize(
    "raw",
    [
        {"length": {"min": 1, "max": 2}},  # unknown parameter
        {"locked": ["nope"]},  # unknown locked parameter
        {"L": {"min": 1.5, "max": 0.5}},  # min > max
        {"L": {"min": 0.5, "max": 5.0}},  # outside the schema range (max 2.0)
        {"theta0": {"choices": [5, 200]}},  # a choice outside the range
        {"g": {"min": 1, "max": 10}},  # g is an enum: choices only
        {"g": {"choices": [9.81, 5.0]}},  # 5.0 is not one of the enum values
        {"L": {"min": 0.5, "max": 1.5, "step": 0}},  # step must be positive
        {"L": {"min": 0.5, "max": 1.5, "extra": 1}},  # unknown key in a rule
        {"theta0": {"choices": []}},
    ],
)
def test_invalid_rules_rejected(raw):
    with pytest.raises(VariantRulesError):
        parse_variant_rules(raw, Pendulum)

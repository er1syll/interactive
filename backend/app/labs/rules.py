"""Variant rules: which twin parameters differ between students, and how.

Stored in ``labs.variant_rules`` in the same shape teachers write in YAML::

    L:      {min: 0.5, max: 1.5, step: 0.1}
    theta0: {choices: [5, 8, 10]}
    locked: [L, g]

``locked`` lists parameters the student can't change in the workspace.
MVP Step 4 adds generating a student's parameters from these rules.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from twinlab_engine import TwinModel


class RangeRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min: float
    max: float
    step: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _ordered(self) -> RangeRule:
        if self.min > self.max:
            raise ValueError(f"min {self.min} is greater than max {self.max}")
        return self


class ChoiceRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    choices: list[float] = Field(min_length=1)


class VariantRules(BaseModel):
    params: dict[str, RangeRule | ChoiceRule] = Field(default_factory=dict)
    locked: list[str] = Field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            name: rule.model_dump(exclude_none=True) for name, rule in self.params.items()
        }
        if self.locked:
            data["locked"] = list(self.locked)
        return data


class VariantRulesError(ValueError):
    pass


def parse_variant_rules(raw: Mapping[str, Any], model: type[TwinModel]) -> VariantRules:
    """Parse and check rules against the twin's parameter schema."""
    data = dict(raw)
    locked = data.pop("locked", [])
    try:
        rules = VariantRules.model_validate({"params": data, "locked": locked})
    except ValidationError as exc:
        raise VariantRulesError(str(exc)) from None

    props: dict[str, Any] = model.param_schema["properties"]
    for name in [*rules.params, *rules.locked]:
        if name not in props:
            raise VariantRulesError(f"unknown parameter {name!r} for twin {model.key!r}")

    for name, rule in rules.params.items():
        spec = props[name]
        if isinstance(rule, RangeRule):
            if "enum" in spec:
                raise VariantRulesError(f"{name} takes fixed values: use choices, not a range")
            values = [rule.min, rule.max]
        else:
            values = rule.choices
        for value in values:
            try:
                model.validate_params({name: value})
            except ValueError as exc:
                raise VariantRulesError(f"rule for {name}: {exc}") from None
    return rules

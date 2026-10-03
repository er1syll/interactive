"""Per-student lab variants: each student gets their own parameter values.

The seed is derived from (assignment, student), so generating again gives the
same values. The result is stored in ``lab_variants`` on first use anyway, so
later changes to the lab don't move a student's numbers mid-assignment.
"""

from __future__ import annotations

import hashlib
import math
import random
import uuid
from decimal import Decimal

from twinlab_engine import TwinModel

from .rules import ChoiceRule, VariantRules, parse_variant_rules

_FREE_DECIMALS = 4
"""Rounding for ranges without a step, so values are readable in the UI."""


def variant_seed(assignment_id: uuid.UUID, student_id: uuid.UUID) -> int:
    """Stable 63-bit seed (fits a Postgres bigint) for one student in one assignment."""
    digest = hashlib.sha256(f"{assignment_id}:{student_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big") >> 1


def _decimals(step: float) -> int:
    exponent = Decimal(str(step)).normalize().as_tuple().exponent
    return max(0, -exponent) if isinstance(exponent, int) else _FREE_DECIMALS


def generate_params(rules: VariantRules, base: dict[str, float], seed: int) -> dict[str, float]:
    """Apply the rules on top of ``base`` (twin defaults + the lab's fixed params)."""
    rng = random.Random(seed)
    params = dict(base)
    for name in sorted(rules.params):  # fixed order: same seed, same values
        rule = rules.params[name]
        if isinstance(rule, ChoiceRule):
            value = rng.choice(rule.choices)
        elif rule.step is not None:
            steps = math.floor((rule.max - rule.min) / rule.step + 1e-9)
            value = round(rule.min + rng.randint(0, steps) * rule.step, _decimals(rule.step))
        else:
            value = round(rng.uniform(rule.min, rule.max), _FREE_DECIMALS)
        params[name] = float(value)
    return params


def build_variant(
    model_cls: type[TwinModel],
    variant_rules: dict[str, object],
    fixed_params: dict[str, float],
    assignment_id: uuid.UUID,
    student_id: uuid.UUID,
) -> tuple[dict[str, float], int]:
    """Full, validated parameter set for one student, and the seed used."""
    rules = parse_variant_rules(variant_rules, model_cls)
    base = model_cls.validate_params(fixed_params)
    seed = variant_seed(assignment_id, student_id)
    return model_cls.validate_params(generate_params(rules, base, seed)), seed

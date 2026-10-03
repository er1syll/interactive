"""Registry of all twin models, keyed by ``TwinModel.key``.

The seed script (Step 3) fills the ``twin_models`` table from this registry,
so the Python class stays the single source of truth for schemas.
"""

from __future__ import annotations

from ..base import TwinModel
from .pendulum import Pendulum

MODELS: dict[str, type[TwinModel]] = {
    Pendulum.key: Pendulum,
}


def get_model(key: str) -> TwinModel:
    try:
        return MODELS[key]()
    except KeyError:
        raise KeyError(f"unknown twin model {key!r}; known: {sorted(MODELS)}") from None

"""Seed the database: ``uv run python -m app.seed --help`` (run from backend/)."""

from pathlib import Path

from .loader import SeedError, SeedReport, check_lab, run_seed

DATA_DIR = Path(__file__).resolve().parents[2] / "seed_data"

__all__ = ["DATA_DIR", "SeedError", "SeedReport", "check_lab", "run_seed"]

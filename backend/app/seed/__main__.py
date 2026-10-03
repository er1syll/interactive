"""Command line: ``uv run python -m app.seed [--reset] [--demo | --no-demo]``.

Demo users (development only by default) share one password, SEED_PASSWORD.
If it isn't set and a demo user has to be created, a random one is generated and
saved to backend/.env.seed (gitignored), which the app settings read next time.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import secrets
import sys
from pathlib import Path

from app.core.config import BACKEND_DIR, Settings, get_settings
from app.core.db import SessionLocal, engine

from . import DATA_DIR
from .loader import SeedError, run_seed

SEED_ENV_FILE = BACKEND_DIR / ".env.seed"


def resolve_password(settings: Settings, env_file: Path = SEED_ENV_FILE) -> tuple[str, str | None]:
    """Demo password and a note for the user if one was just generated."""
    if settings.seed_password:
        return settings.seed_password, None
    if settings.app_env == "production":
        raise SeedError("set SEED_PASSWORD to create demo users in production")
    password = secrets.token_urlsafe(12)
    fd = os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as fh:
        fh.write(f"SEED_PASSWORD={password}\n")
    note = f"Demo users' password was generated and saved to {env_file}"
    if Path("/.dockerenv").exists():
        note += "\n  Inside the container: docker compose exec backend cat .env.seed"
    return password, note


async def _run(args: argparse.Namespace) -> None:
    settings = get_settings()
    demo = args.demo if args.demo is not None else settings.app_env != "production"
    notes: list[str] = []

    def provide_password() -> str:  # only called if a demo user needs a password
        password, note = resolve_password(settings)
        if note:
            notes.append(note)
        return password

    try:
        async with SessionLocal() as session:
            report = await run_seed(
                session,
                data_dir=DATA_DIR,
                app_env=settings.app_env,
                demo=demo,
                password=provide_password if demo else None,
                reset=args.reset,
                reset_passwords=args.reset_passwords,
            )
            await session.commit()
    finally:
        await engine.dispose()
    print(report.summary())
    if demo:
        print("Demo users: see backend/seed_data/demo.yaml (all share SEED_PASSWORD).")
    for note in notes:
        print(note)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.seed",
        description="Load the twin catalog, lab content and (in development) demo users.",
    )
    parser.add_argument(
        "--reset", action="store_true", help="delete all data first (refused in production)"
    )
    parser.add_argument(
        "--reset-passwords",
        action="store_true",
        help="set every demo user's password to SEED_PASSWORD again",
    )
    demo = parser.add_mutually_exclusive_group()
    demo.add_argument(
        "--demo",
        dest="demo",
        action="store_true",
        default=None,
        help="load demo users and assignments (default outside production)",
    )
    demo.add_argument(
        "--no-demo", dest="demo", action="store_false", help="only the twin catalog and lab content"
    )
    args = parser.parse_args(argv)
    try:
        asyncio.run(_run(args))
    except SeedError as exc:
        print(f"✗ Seed failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

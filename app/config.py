"""Config loader for studio-courses."""

from __future__ import annotations

import os


def _env_first(*names: str) -> str:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def read_config() -> dict:
    db_url = os.environ.get("DATABASE_URL")
    if not db_url:
        raise RuntimeError("DATABASE_URL is required")

    return {
        "DATABASE_URL": db_url,
        "SERVICE_NAME": os.environ.get("SERVICE_NAME", "studio-courses"),
        "TODOIST_TEST_API_TOKEN": _env_first("TODOIST_TEST_API_TOKEN", "TODO_API_DEV_TOKEN"),
        "TODOIST_PROD_API_TOKEN": _env_first("TODOIST_PROD_API_TOKEN", "TODO_API_PROD_TOKEN"),
        "TODOIST_RECONCILE_ENABLED": os.environ.get("TODOIST_RECONCILE_ENABLED", "false"),
        "TODOIST_RECONCILE_DRY_RUN": os.environ.get("TODOIST_RECONCILE_DRY_RUN", "true"),
        "TODOIST_RECONCILE_INTERVAL_SECONDS": int(
            os.environ.get("TODOIST_RECONCILE_INTERVAL_SECONDS", "60")
        ),
    }

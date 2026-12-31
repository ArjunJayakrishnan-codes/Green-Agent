"""Shared fixtures for GreenAgent backend tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
TESTS_ROOT = Path(__file__).resolve().parent
for p in (str(BACKEND_ROOT), str(TESTS_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.config import Settings
from app.db.database import DatabaseManager


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test_greenagent.db"
    return Settings(
        database_url=f"sqlite:///{db_file.as_posix()}",
        model_small="qwen2.5:0.5b",
        model_medium="qwen2.5:3b",
        model_large="qwen2.5:7b",
        codecarbon_enabled=False,
        codecarbon_output_dir=str(tmp_path / "cc"),
        carbon_intensity_g_per_kwh_override=500.0,
    )


@pytest.fixture
def db_manager(test_settings: Settings) -> DatabaseManager:
    mgr = DatabaseManager(test_settings.resolved_database_url())
    mgr.init_schema()
    yield mgr
    mgr.dispose()

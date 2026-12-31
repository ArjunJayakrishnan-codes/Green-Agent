"""Unit tests for EnergyMeasurementService serialization and honest fallback."""

from __future__ import annotations

import asyncio

import pytest

from app.config import Settings
from app.schemas import MeasurementConfidence, MeasurementType
from app.services.energy import EnergyMeasurementService


@pytest.mark.asyncio
async def test_psutil_fallback_labels_estimated(test_settings: Settings) -> None:
    svc = EnergyMeasurementService(test_settings)

    async def dummy_infer() -> str:
        await asyncio.sleep(0.05)
        return "ok"

    result, m = await svc.measure("qwen2.5:0.5b", dummy_infer)
    assert result == "ok"
    assert m.measurement_type == MeasurementType.ESTIMATED
    assert m.measurement_method == "psutil_tdp_fallback"
    assert m.measurement_confidence == MeasurementConfidence.LOW
    assert m.energy_kwh is not None and m.energy_kwh > 0
    assert m.carbon_kg is not None and m.carbon_kg > 0
    assert "Not a hardware measurement" in m.limitations


@pytest.mark.asyncio
async def test_concurrent_measurements_are_serialized(test_settings: Settings) -> None:
    svc = EnergyMeasurementService(test_settings)
    active = 0
    max_concurrent = 0

    async def work() -> str:
        nonlocal active, max_concurrent
        active += 1
        max_concurrent = max(max_concurrent, active)
        await asyncio.sleep(0.08)
        active -= 1
        return "done"

    (_r1, m1), (_r2, m2) = await asyncio.gather(
        svc.measure("qwen2.5:0.5b", work),
        svc.measure("qwen2.5:3b", work),
    )
    assert max_concurrent == 1
    assert max(m1.queue_wait_ms, m2.queue_wait_ms) >= 50.0


@pytest.mark.asyncio
async def test_exception_propagates_and_releases_lock(test_settings: Settings) -> None:
    svc = EnergyMeasurementService(test_settings)

    async def boom() -> str:
        raise RuntimeError("inference boom")

    with pytest.raises(RuntimeError, match="inference boom"):
        await svc.measure("qwen2.5:0.5b", boom)

    # Lock must be released so subsequent measurements proceed
    res, _ = await svc.measure("qwen2.5:0.5b", lambda: asyncio.sleep(0.01, result="recovered"))
    assert res == "recovered"

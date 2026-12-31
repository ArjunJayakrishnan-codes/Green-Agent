"""CodeCarbon-backed energy and carbon measurement layer for GreenAgent.

Design principles for honest research-grade attribution:
  1. Serializes measurements with an asyncio.Lock so concurrent requests never
     overlap on machine-wide CPU/RAM power counters and produce misleading
     per-task attribution.
  2. Distinguishes direct hardware counters (Windows EMI, RAPL, Intel Power
     Gadget, NVML) from software estimation models (TDP x CPU load, constant
     power, or psutil fallback).
  3. Explicitly reports `measurement_type`, `measurement_method`,
     `measurement_confidence`, and `limitations` on every measurement.
  4. Never fabricates energy values if measurement fails.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

import psutil

from app.config import Settings
from app.schemas import EnergyMeasurement, MeasurementConfidence, MeasurementType

logger = logging.getLogger(__name__)

T = TypeVar("T")

_CODECARBON_AVAILABLE = False
_CODECARBON_VERSION = "unavailable"
_OutputMethod = None
try:
    import codecarbon

    _CODECARBON_AVAILABLE = True
    _CODECARBON_VERSION = getattr(codecarbon, "__version__", "unknown")
    try:
        from codecarbon.output_methods.base_output import OutputMethod as _OutputMethod  # type: ignore
    except Exception:
        _OutputMethod = None
except ImportError:
    logger.warning("codecarbon package is not installed; falling back to psutil TDP estimator.")


def _classify_codecarbon_backend(tracker: Any) -> tuple[str, MeasurementType, MeasurementConfidence, str]:
    """Inspect initialized CodeCarbon tracker hardware backends accurately."""
    hardware = getattr(tracker, "_hardware", []) or []
    hw_labels = [repr(h) for h in hardware]
    hw_joined = " ".join(hw_labels).lower()

    cpu_method = "unknown"
    has_direct_cpu_meter = False
    if "windows emi" in hw_joined or "windows_emi" in hw_joined:
        cpu_method = "windows_emi"
        has_direct_cpu_meter = True
    elif "rapl" in hw_joined:
        cpu_method = "rapl"
        has_direct_cpu_meter = True
    elif "powergadget" in hw_joined or "power gadget" in hw_joined:
        cpu_method = "intel_power_gadget"
        has_direct_cpu_meter = True
    elif "cpu" in hw_joined and "tdp" in hw_joined:
        cpu_method = "tdp_load_model"
    elif "constant" in hw_joined:
        cpu_method = "constant_fallback"
    elif "cpu" in hw_joined:
        cpu_method = "cpu_model_estimate"

    ram_note = "RAM energy uses CodeCarbon's constant power estimation model." if "ram" in hw_joined else ""

    if has_direct_cpu_meter:
        method = f"codecarbon:{cpu_method}"
        m_type = MeasurementType.MEASURED
        confidence = MeasurementConfidence.MEDIUM
        limitations = (
            f"CPU energy measured via hardware counter ({cpu_method}) at whole-machine scope "
            "(includes OS/background activity, not strictly isolated to the Ollama subprocess). "
            f"{ram_note} Requests are serialized during measurement to prevent concurrent overlap."
        ).strip()
    else:
        method = f"codecarbon:{cpu_method}"
        m_type = MeasurementType.ESTIMATED
        confidence = MeasurementConfidence.LOW
        limitations = (
            f"Direct hardware energy counters unavailable; CodeCarbon used software model ({cpu_method}). "
            f"{ram_note} Values are machine-level estimates, not isolated per-request measurements."
        ).strip()

    return method, m_type, confidence, limitations


class EnergyMeasurementService:
    """Measures energy/carbon around an async inference call with strict serialization."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = asyncio.Lock()
        self._cached_mode: str | None = None
        self._cached_intensity: float | None = None
        self._cached_intensity_source: str | None = None

    @property
    def codecarbon_available(self) -> bool:
        return _CODECARBON_AVAILABLE and self.settings.codecarbon_enabled

    def probe_capabilities(self) -> tuple[bool, str, float, str]:
        """Return `(available, mode_label, carbon_intensity_g_per_kwh, source)`."""
        if self._cached_mode is not None and self._cached_intensity is not None and self._cached_intensity_source is not None:
            return (
                self.codecarbon_available,
                self._cached_mode,
                self._cached_intensity,
                self._cached_intensity_source,
            )

        intensity = self.settings.carbon_intensity_default_g_per_kwh
        source = "configured_default"
        if self.settings.carbon_intensity_g_per_kwh_override is not None:
            intensity = self.settings.carbon_intensity_g_per_kwh_override
            source = "env_override"

        mode = "disabled" if not self.settings.codecarbon_enabled else "psutil_tdp_fallback"
        if self.codecarbon_available:
            try:
                tracker = self._build_tracker()
                # CodeCarbon 3.x populates `_hardware` and `_geo` lazily inside start().
                tracker.start()
                method, _m_type, _conf, _lim = _classify_codecarbon_backend(tracker)
                mode = f"{method} (v{_CODECARBON_VERSION})"
                tracker.stop()
                data = getattr(tracker, "final_emissions_data", None)
                if self.settings.carbon_intensity_g_per_kwh_override is None and data is not None:
                    e_kwh = getattr(data, "energy_consumed", None)
                    c_kg = getattr(data, "emissions", None)
                    iso = getattr(data, "country_iso_code", None) or self.settings.codecarbon_country_iso_code
                    if e_kwh and e_kwh > 0 and c_kg is not None and c_kg > 0:
                        intensity = round((float(c_kg) / float(e_kwh)) * 1000.0, 2)
                        source = f"codecarbon_grid_{iso}"
                    else:
                        # Fallback lookup using tracker._emissions if delta energy was 0 during instant probe
                        em_obj = getattr(tracker, "_emissions", None)
                        geo = getattr(tracker, "_geo", None)
                        if em_obj is not None and geo is not None and hasattr(em_obj, "get_country_emissions"):
                            sample_kg = em_obj.get_country_emissions(energy=1.0, geo=geo)
                            if isinstance(sample_kg, (int, float)) and sample_kg > 0:
                                intensity = round(float(sample_kg) * 1000.0, 2)
                                source = f"codecarbon_grid_{getattr(geo, 'country_iso_code', iso)}"
            except Exception as exc:
                logger.warning("CodeCarbon probe failed; using fallback estimator: %s", exc)
                mode = f"psutil_tdp_fallback (codecarbon_error: {type(exc).__name__})"

        self._cached_mode = mode
        self._cached_intensity = intensity
        self._cached_intensity_source = source
        return self.codecarbon_available, mode, intensity, source

    def get_carbon_intensity(self) -> tuple[float, str]:
        _, _, intensity, source = self.probe_capabilities()
        return intensity, source

    def _build_tracker(self) -> Any:
        from codecarbon import EmissionsTracker, OfflineEmissionsTracker

        common_kwargs: dict[str, Any] = {
            "project_name": "GreenAgent",
            "log_level": "error",
            "measure_power_secs": 15,
            "allow_multiple_runs": True,
            "tracking_mode": "machine",
        }
        if _OutputMethod is not None:
            common_kwargs["output_methods"] = []
        else:
            common_kwargs["save_to_file"] = False

        if self.settings.cpu_tdp_watts_override is not None:
            common_kwargs["force_cpu_power"] = self.settings.cpu_tdp_watts_override

        if self.settings.codecarbon_offline_mode:
            return OfflineEmissionsTracker(
                country_iso_code=self.settings.codecarbon_country_iso_code,
                **common_kwargs,
            )
        return EmissionsTracker(**common_kwargs)

    async def measure(
        self,
        model: str,
        coro_factory: Callable[[], Awaitable[T]],
    ) -> tuple[T, EnergyMeasurement]:
        """Run `coro_factory()` under serialized energy measurement.

        Returns `(result, EnergyMeasurement)`. Even if `coro_factory()` raises,
        the tracker is cleanly stopped in `finally`.
        """
        wait_start = time.perf_counter()
        async with self._lock:
            queue_wait_ms = round((time.perf_counter() - wait_start) * 1000.0, 2)

            if self.codecarbon_available:
                return await self._measure_with_codecarbon(model, coro_factory, queue_wait_ms)
            return await self._measure_with_psutil_fallback(model, coro_factory, queue_wait_ms)

    async def _measure_with_codecarbon(
        self,
        model: str,
        coro_factory: Callable[[], Awaitable[T]],
        queue_wait_ms: float,
    ) -> tuple[T, EnergyMeasurement]:
        try:
            tracker = await asyncio.to_thread(self._build_tracker)
        except Exception as exc:
            logger.warning("Failed to initialize CodeCarbon tracker: %s. Using psutil fallback.", exc)
            return await self._measure_with_psutil_fallback(model, coro_factory, queue_wait_ms)

        start_perf = time.perf_counter()
        try:
            await asyncio.to_thread(tracker.start)
        except Exception as exc:
            logger.warning("CodeCarbon start() failed: %s. Using psutil fallback.", exc)
            return await self._measure_with_psutil_fallback(model, coro_factory, queue_wait_ms)

        # CodeCarbon 3.x populates `_hardware` inside `start()`, so classify here.
        method, m_type, confidence, limitations = _classify_codecarbon_backend(tracker)
        self._cached_mode = f"{method} (v{_CODECARBON_VERSION})"

        emissions_kg: float | None = None
        caught_exc: BaseException | None = None
        result: T | None = None
        try:
            result = await coro_factory()
        except BaseException as exc:
            caught_exc = exc
        finally:
            duration_ms = round((time.perf_counter() - start_perf) * 1000.0, 2)
            try:
                emissions_kg = await asyncio.to_thread(tracker.stop)
            except Exception as stop_exc:
                logger.error("CodeCarbon stop() failed: %s", stop_exc)
                emissions_kg = None

        if caught_exc is not None:
            raise caught_exc

        data = getattr(tracker, "final_emissions_data", None)
        energy_kwh = float(data.energy_consumed) if data and data.energy_consumed is not None else None
        cpu_energy = float(data.cpu_energy) if data and data.cpu_energy is not None else None
        ram_energy = float(data.ram_energy) if data and data.ram_energy is not None else None
        gpu_energy = float(data.gpu_energy) if data and data.gpu_energy is not None else None
        cpu_power = float(data.cpu_power) if data and data.cpu_power is not None else None
        ram_power = float(data.ram_power) if data and data.ram_power is not None else None
        gpu_power = float(data.gpu_power) if data and data.gpu_power is not None else None

        # Derive actual carbon intensity applied or apply explicit env override
        intensity_override = self.settings.carbon_intensity_g_per_kwh_override
        if intensity_override is not None:
            intensity = intensity_override
            intensity_source = "env_override"
            carbon_kg = (energy_kwh * (intensity / 1000.0)) if energy_kwh is not None else None
        else:
            carbon_kg = float(emissions_kg) if emissions_kg is not None else (
                float(data.emissions) if data and data.emissions is not None else None
            )
            if energy_kwh and energy_kwh > 0 and carbon_kg is not None:
                intensity = round((carbon_kg / energy_kwh) * 1000.0, 2)
                iso = getattr(data, "country_iso_code", None) or self.settings.codecarbon_country_iso_code
                intensity_source = f"codecarbon_grid_{iso}"
                self._cached_intensity = intensity
                self._cached_intensity_source = intensity_source
            else:
                intensity, intensity_source = self.get_carbon_intensity()

        if energy_kwh is None:
            m_type = MeasurementType.UNAVAILABLE
            confidence = MeasurementConfidence.NONE
            limitations = "CodeCarbon did not return energy data for this execution."

        raw_meta: dict[str, Any] = {}
        if data is not None:
            raw_meta = {
                "codecarbon_version": getattr(data, "codecarbon_version", _CODECARBON_VERSION),
                "tracking_mode": getattr(data, "tracking_mode", "machine"),
                "country_iso_code": getattr(data, "country_iso_code", None),
                "cpu_model": getattr(data, "cpu_model", None),
                "gpu_count": getattr(data, "gpu_count", 0),
                "codecarbon_duration_s": getattr(data, "duration", None),
                "ram_total_gb": getattr(data, "ram_total_size", None),
            }

        measurement = EnergyMeasurement(
            energy_kwh=round(energy_kwh, 10) if energy_kwh is not None else None,
            carbon_kg=round(carbon_kg, 12) if carbon_kg is not None else None,
            cpu_energy_kwh=round(cpu_energy, 10) if cpu_energy is not None else None,
            ram_energy_kwh=round(ram_energy, 10) if ram_energy is not None else None,
            gpu_energy_kwh=round(gpu_energy, 10) if gpu_energy is not None else None,
            cpu_power_w=round(cpu_power, 3) if cpu_power is not None else None,
            ram_power_w=round(ram_power, 3) if ram_power is not None else None,
            gpu_power_w=round(gpu_power, 3) if gpu_power is not None else None,
            duration_ms=duration_ms,
            queue_wait_ms=queue_wait_ms,
            model=model,
            carbon_intensity_g_per_kwh=intensity,
            carbon_intensity_source=intensity_source,
            measurement_type=m_type,
            measurement_method=method,
            measurement_confidence=confidence,
            limitations=limitations,
            raw_metadata=raw_meta,
        )
        return result, measurement  # type: ignore[return-value]

    async def _measure_with_psutil_fallback(
        self,
        model: str,
        coro_factory: Callable[[], Awaitable[T]],
        queue_wait_ms: float,
    ) -> tuple[T, EnergyMeasurement]:
        """Honest fallback estimator when CodeCarbon is disabled or unavailable."""
        # Prime CPU percent measurement
        psutil.cpu_percent(interval=None)
        start_perf = time.perf_counter()
        result = await coro_factory()
        duration_s = max(0.001, time.perf_counter() - start_perf)
        duration_ms = round(duration_s * 1000.0, 2)
        cpu_pct = psutil.cpu_percent(interval=None)

        # Conservative TDP assumption only if explicitly configured or flagged clearly as fallback
        tdp_w = self.settings.cpu_tdp_watts_override if self.settings.cpu_tdp_watts_override is not None else 28.0
        est_cpu_w = tdp_w * max(0.05, min(1.0, cpu_pct / 100.0))
        est_ram_w = 5.0
        energy_kwh = ((est_cpu_w + est_ram_w) * (duration_s / 3600.0)) / 1000.0
        intensity, intensity_source = self.get_carbon_intensity()
        carbon_kg = energy_kwh * (intensity / 1000.0)

        tdp_note = (
            f"configured override {tdp_w:.1f}W"
            if self.settings.cpu_tdp_watts_override is not None
            else f"assumed mobile/desktop TDP {tdp_w:.1f}W"
        )
        measurement = EnergyMeasurement(
            energy_kwh=round(energy_kwh, 10),
            carbon_kg=round(carbon_kg, 12),
            cpu_energy_kwh=round((est_cpu_w * (duration_s / 3600.0)) / 1000.0, 10),
            ram_energy_kwh=round((est_ram_w * (duration_s / 3600.0)) / 1000.0, 10),
            gpu_energy_kwh=0.0,
            cpu_power_w=round(est_cpu_w, 3),
            ram_power_w=est_ram_w,
            gpu_power_w=0.0,
            duration_ms=duration_ms,
            queue_wait_ms=queue_wait_ms,
            model=model,
            carbon_intensity_g_per_kwh=intensity,
            carbon_intensity_source=intensity_source,
            measurement_type=MeasurementType.ESTIMATED,
            measurement_method="psutil_tdp_fallback",
            measurement_confidence=MeasurementConfidence.LOW,
            limitations=(
                f"CodeCarbon unavailable/disabled; estimated from system CPU utilization ({cpu_pct:.1f}%) "
                f"times {tdp_note} plus {est_ram_w:.1f}W RAM estimate. Not a hardware measurement."
            ),
            raw_metadata={"cpu_percent": cpu_pct, "assumed_tdp_w": tdp_w},
        )
        return result, measurement

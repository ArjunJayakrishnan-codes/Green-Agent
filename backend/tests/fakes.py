"""Deterministic test doubles used strictly in unit tests."""

from __future__ import annotations

from typing import Any

from app.config import Settings
from app.schemas import EnergyMeasurement, MeasurementConfidence, MeasurementType
from app.services.energy import EnergyMeasurementService
from app.services.ollama_client import OllamaGenerateResult


class FakeOllamaClient:
    """Mock Ollama client strictly for unit tests."""

    def __init__(
        self,
        available_models: set[str] | None = None,
        responses: dict[str, Any] | None = None,
    ) -> None:
        self.available_models = (
            available_models
            if available_models is not None
            else {"qwen2.5:0.5b", "qwen2.5:3b", "qwen2.5:7b"}
        )
        self.responses = responses or {}
        self.calls: list[tuple[str, str]] = []

    async def list_models(self, timeout: float = 5.0) -> list[dict[str, Any]]:
        return [
            {
                "name": name,
                "size": 1_000_000_000,
                "details": {"parameter_size": "test", "family": "qwen2"},
            }
            for name in sorted(self.available_models)
        ]

    async def list_model_names(self, timeout: float = 5.0) -> set[str]:
        return set(self.available_models)

    async def generate(self, model: str, prompt: str, **kwargs: Any) -> OllamaGenerateResult:
        self.calls.append((model, prompt))
        outcome = self.responses.get(model)
        if isinstance(outcome, Exception):
            raise outcome
        if callable(outcome):
            return outcome(model, prompt)
        if isinstance(outcome, OllamaGenerateResult):
            return outcome
        text = (
            outcome
            if isinstance(outcome, str)
            else (
                "Here is a clear, complete, and well-structured response addressing your request. "
                "Because multiple factors matter, we therefore conclude with a concise summary."
            )
        )
        return OllamaGenerateResult(
            model=model,
            response_text=text,
            latency_ms=120.0 if "0.5b" in model else (450.0 if "3b" in model else 950.0),
            input_tokens=20,
            output_tokens=45,
            total_duration_ns=120_000_000,
            load_duration_ns=10_000_000,
            eval_duration_ns=110_000_000,
            done_reason="stop",
            raw_meta={"done": True, "done_reason": "stop"},
        )


class FakeEnergyService(EnergyMeasurementService):
    """Deterministic measurement double for unit tests only."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        self.energy_by_model = {
            "qwen2.5:0.5b": 0.000010,
            "qwen2.5:3b": 0.000040,
            "qwen2.5:7b": 0.000100,
        }

    def probe_capabilities(self) -> tuple[bool, str, float, str]:
        return False, "fake_unit_test_meter", 500.0, "test_override"

    async def measure(self, model: str, coro_factory):
        result = await coro_factory()
        e_kwh = self.energy_by_model.get(model, 0.000050)
        carbon_kg = e_kwh * 0.5  # 500 gCO2/kWh
        return result, EnergyMeasurement(
            energy_kwh=e_kwh,
            carbon_kg=carbon_kg,
            duration_ms=100.0,
            queue_wait_ms=0.0,
            model=model,
            carbon_intensity_g_per_kwh=500.0,
            carbon_intensity_source="test_override",
            measurement_type=MeasurementType.ESTIMATED,
            measurement_method="unit_test_double",
            measurement_confidence=MeasurementConfidence.LOW,
            limitations="Deterministic unit test double; not a real measurement.",
        )

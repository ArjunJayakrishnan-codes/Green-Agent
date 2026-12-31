"""Async HTTP client for local Ollama LLM inference."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class OllamaError(RuntimeError):
    """Base error raised when interacting with Ollama."""


class OllamaUnavailableError(OllamaError):
    """Raised when the Ollama daemon cannot be reached."""


class OllamaModelNotFoundError(OllamaError):
    """Raised when a requested model is not installed in Ollama."""


class OllamaTimeoutError(OllamaError):
    """Raised when an inference request exceeds the configured timeout."""


@dataclass
class OllamaGenerateResult:
    model: str
    response_text: str
    latency_ms: float
    input_tokens: int | None
    output_tokens: int | None
    total_duration_ns: int | None
    load_duration_ns: int | None
    eval_duration_ns: int | None
    done_reason: str | None
    raw_meta: dict[str, Any]


def _format_ollama_error(exc: Exception, base_url: str) -> str:
    return f"Ollama server at {base_url} failed: {exc}"


class OllamaClient:
    """Thin, reliable async wrapper around Ollama's REST API."""

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float = 300.0,
        num_ctx: int = 4096,
        num_predict: int | None = 768,
        keep_alive: str = "10m",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.num_ctx = num_ctx
        self.num_predict = num_predict
        self.keep_alive = keep_alive
        self._transport = transport

    def _make_client(self, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout, connect=min(10.0, timeout)),
            transport=self._transport,
        )

    async def list_models(self, timeout: float = 15.0) -> list[dict[str, Any]]:
        """Return installed models from `GET /api/tags`."""
        try:
            async with self._make_client(timeout=timeout) as client:
                resp = await client.get("/api/tags")
                resp.raise_for_status()
                payload = resp.json()
                models = payload.get("models", [])
                if not isinstance(models, list):
                    raise OllamaError("Unexpected /api/tags payload: 'models' is not a list")
                return models
        except httpx.TimeoutException as exc:
            raise OllamaUnavailableError(
                f"Timed out connecting to Ollama at {self.base_url} ({timeout}s)"
            ) from exc
        except httpx.ConnectError as exc:
            raise OllamaUnavailableError(
                f"Could not connect to Ollama at {self.base_url}. Ensure `ollama serve` is running."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise OllamaError(
                f"Ollama /api/tags returned HTTP {exc.response.status_code}: {exc.response.text}"
            ) from exc
        except httpx.RequestError as exc:
            raise OllamaUnavailableError(_format_ollama_error(exc, self.base_url)) from exc

    async def list_model_names(self, timeout: float = 15.0) -> set[str]:
        models = await self.list_models(timeout=timeout)
        names: set[str] = set()
        for entry in models:
            name = entry.get("name")
            if isinstance(name, str) and name:
                names.add(name)
        return names

    async def generate(
        self,
        model: str,
        prompt: str,
        system: str | None = None,
        timeout_seconds: float | None = None,
        temperature: float = 0.2,
    ) -> OllamaGenerateResult:
        """Run streaming NDJSON generation against `POST /api/generate`.

        Streaming keeps remote tunnels/proxies (e.g., Cloudflare, Render) alive
        by emitting bytes as tokens are generated while preserving exact token
        counts, timings, and fallback parsing for single-JSON mock responses.
        """
        effective_timeout = timeout_seconds if timeout_seconds is not None else self.timeout_seconds
        options: dict[str, Any] = {
            "temperature": temperature,
            "num_ctx": self.num_ctx,
        }
        if self.num_predict is not None:
            options["num_predict"] = self.num_predict

        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": True,
            "keep_alive": self.keep_alive,
            "options": options,
        }
        if system:
            payload["system"] = system

        start = time.perf_counter()
        chunks: list[str] = []
        final_data: dict[str, Any] = {}
        try:
            async with self._make_client(timeout=effective_timeout) as client:
                async with client.stream("POST", "/api/generate", json=payload) as resp:
                    if resp.status_code == 404:
                        detail = (await resp.aread()).decode("utf-8", "replace")
                        raise OllamaModelNotFoundError(
                            f"Model '{model}' is not available in Ollama at {self.base_url}. "
                            f"Pull it with `ollama pull {model}`. Detail: {detail}"
                        )
                    if resp.status_code >= 400:
                        body_text = (await resp.aread()).decode("utf-8", "replace")
                        if "not found" in body_text.lower():
                            raise OllamaModelNotFoundError(
                                f"Model '{model}' not found in Ollama. Detail: {body_text}"
                            )
                        raise OllamaError(
                            f"Ollama /api/generate failed (HTTP {resp.status_code}) for model '{model}': {body_text}"
                        )

                    saw_line = False
                    async for line in resp.aiter_lines():
                        stripped = line.strip()
                        if not stripped:
                            continue
                        saw_line = True
                        try:
                            frame = json.loads(stripped)
                        except ValueError as exc:
                            raise OllamaError(
                                f"Invalid JSON stream frame from Ollama for model '{model}'"
                            ) from exc
                        if not isinstance(frame, dict):
                            raise OllamaError(
                                f"Invalid JSON stream payload from Ollama for model '{model}'"
                            )
                        if isinstance(frame.get("error"), str):
                            raise OllamaError(
                                f"Ollama error for model '{model}': {frame['error']}"
                            )
                        piece = frame.get("response")
                        if isinstance(piece, str):
                            chunks.append(piece)
                        if frame.get("done") is True or "done_reason" in frame or "eval_count" in frame:
                            final_data = frame

                    if not saw_line:
                        raise OllamaError(
                            f"Ollama returned an empty stream for model '{model}'"
                        )
        except httpx.TimeoutException as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            logger.warning("Ollama timeout for model=%s after %.1f ms", model, elapsed_ms)
            raise OllamaTimeoutError(
                f"Ollama inference timed out for model '{model}' after {effective_timeout:.1f}s"
            ) from exc
        except httpx.ConnectError as exc:
            raise OllamaUnavailableError(
                f"Could not connect to Ollama at {self.base_url}. Ensure `ollama serve` is running."
            ) from exc
        except httpx.RequestError as exc:
            raise OllamaUnavailableError(_format_ollama_error(exc, self.base_url)) from exc

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        data = final_data or {}
        if not chunks and not isinstance(data.get("response"), str):
            raise OllamaError(
                f"Ollama response missing string 'response' field for model '{model}'"
            )

        response_text = "".join(chunks) if chunks else str(data.get("response", ""))

        # Prefer wall-clock latency while also retaining Ollama's internal nanosecond timings.
        total_duration_ns = data.get("total_duration")
        input_tokens = data.get("prompt_eval_count")
        output_tokens = data.get("eval_count")

        return OllamaGenerateResult(
            model=model,
            response_text=response_text,
            latency_ms=round(elapsed_ms, 2),
            input_tokens=int(input_tokens) if isinstance(input_tokens, int) else None,
            output_tokens=int(output_tokens) if isinstance(output_tokens, int) else None,
            total_duration_ns=int(total_duration_ns) if isinstance(total_duration_ns, int) else None,
            load_duration_ns=int(data["load_duration"]) if isinstance(data.get("load_duration"), int) else None,
            eval_duration_ns=int(data["eval_duration"]) if isinstance(data.get("eval_duration"), int) else None,
            done_reason=data.get("done_reason") if isinstance(data.get("done_reason"), str) else None,
            raw_meta={
                k: data[k]
                for k in ("done", "done_reason", "total_duration", "load_duration", "eval_duration")
                if k in data
            },
        )

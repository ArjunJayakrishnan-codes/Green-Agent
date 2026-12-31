"""Unit tests for OllamaClient failure and success handling via httpx.MockTransport."""

from __future__ import annotations

import json

import httpx
import pytest

from app.services.ollama_client import (
    OllamaClient,
    OllamaError,
    OllamaModelNotFoundError,
    OllamaTimeoutError,
    OllamaUnavailableError,
)


@pytest.mark.asyncio
async def test_ollama_generate_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/generate"
        body = json.loads(request.content)
        assert body["model"] == "qwen2.5:0.5b"
        assert body["stream"] is False
        return httpx.Response(
            200,
            json={
                "model": "qwen2.5:0.5b",
                "response": "Tokyo is the capital of Japan.",
                "prompt_eval_count": 12,
                "eval_count": 7,
                "total_duration": 150_000_000,
                "done": True,
                "done_reason": "stop",
            },
        )

    client = OllamaClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(handler),
    )
    result = await client.generate("qwen2.5:0.5b", "Capital of Japan?")
    assert result.response_text == "Tokyo is the capital of Japan."
    assert result.input_tokens == 12
    assert result.output_tokens == 7
    assert result.done_reason == "stop"
    assert result.latency_ms >= 0.0


@pytest.mark.asyncio
async def test_ollama_model_not_found() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "model 'missing:1b' not found"})

    client = OllamaClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(OllamaModelNotFoundError):
        await client.generate("missing:1b", "Hello")


@pytest.mark.asyncio
async def test_ollama_connection_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    client = OllamaClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(OllamaUnavailableError):
        await client.list_models()


@pytest.mark.asyncio
async def test_ollama_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out", request=request)

    client = OllamaClient(
        base_url="http://localhost:11434",
        timeout_seconds=1.0,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(OllamaTimeoutError):
        await client.generate("qwen2.5:7b", "Slow prompt")


@pytest.mark.asyncio
async def test_ollama_server_500() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="Internal runner crash")

    client = OllamaClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(OllamaError, match="HTTP 500"):
        await client.generate("qwen2.5:3b", "Crash test")

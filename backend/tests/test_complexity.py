"""Unit tests for the explainable rule-based ComplexityClassifier."""

from __future__ import annotations

from app.schemas import ComplexityLevel, TaskCategory
from app.services.complexity import ComplexityClassifier


def test_simple_qa_classified_low() -> None:
    clf = ComplexityClassifier()
    res, category, inferred = clf.classify("What is the capital of Japan?")
    assert res.level == ComplexityLevel.LOW
    assert res.score < clf.LOW_THRESHOLD
    assert category == TaskCategory.QA
    assert inferred is True
    assert "LOW" in res.explanation


def test_coding_task_classified_medium_or_high() -> None:
    clf = ComplexityClassifier()
    prompt = (
        "Write a Python function using FastAPI to validate JSON input, handle errors, "
        "and explain the time complexity of the algorithm with pytest unit tests."
    )
    res, category, inferred = clf.classify(prompt)
    assert category == TaskCategory.CODING
    assert inferred is True
    assert res.level in {ComplexityLevel.MEDIUM, ComplexityLevel.HIGH}
    assert res.features.code_signal_score > 0.5


def test_complex_multi_step_analysis_classified_high() -> None:
    clf = ComplexityClassifier()
    prompt = (
        "Design a distributed microservice architecture and analyze the trade-offs between "
        "eventual consistency and strong consistency:\n"
        "1. First, compare latency, throughput, and failure modes step-by-step.\n"
        "2. Second, derive the probability equation for quorum read/write overlap with math proof.\n"
        "3. Third, provide Python code implementing a retry state machine with backoff and justify edge cases.\n"
        "4. Finally, evaluate operational implications and carbon optimization constraints across multiple regions.\n"
        + " ".join(["additional technical requirement context"] * 35)
    )
    res, category, inferred = clf.classify(prompt, category=TaskCategory.ANALYSIS)
    assert inferred is False
    assert category == TaskCategory.ANALYSIS
    assert res.level == ComplexityLevel.HIGH
    assert res.score >= clf.HIGH_THRESHOLD
    assert res.features.subtask_count >= 4


def test_explanation_always_populated() -> None:
    clf = ComplexityClassifier()
    res, _, _ = clf.classify("Summarize: solar energy is renewable.", category=TaskCategory.SUMMARIZATION)
    assert res.explanation
    assert "summarization" in res.explanation
    assert 0.0 <= res.score <= 1.0

"""Unit tests for QualityEvaluator heuristics."""

from __future__ import annotations

from app.schemas import ComplexityLevel, QualityRequirement, QualityStatus, TaskCategory
from app.services.quality import QualityEvaluator


def test_empty_response_rejected() -> None:
    ev = QualityEvaluator()
    res = ev.evaluate("Hi", "   ", TaskCategory.QA, ComplexityLevel.LOW, QualityRequirement.STANDARD)
    assert not res.accepted
    assert res.status == QualityStatus.REJECTED
    assert res.score == 0.0


def test_good_coding_response_accepted() -> None:
    ev = QualityEvaluator()
    resp = (
        "Here is a clean Python function implementing binary search on a sorted list:\n\n"
        "```python\n"
        "def binary_search(nums: list[int], target: int) -> int:\n"
        "    lo, hi = 0, len(nums) - 1\n"
        "    while lo <= hi:\n"
        "        mid = (lo + hi) // 2\n"
        "        if nums[mid] == target:\n"
        "            return mid\n"
        "        if nums[mid] < target:\n"
        "            lo = mid + 1\n"
        "        else:\n"
        "            hi = mid - 1\n"
        "    return -1\n"
        "```\n\n"
        "It runs in O(log n) time and O(1) extra space."
    )
    res = ev.evaluate(
        "Write a Python binary search function",
        resp,
        TaskCategory.CODING,
        ComplexityLevel.MEDIUM,
        QualityRequirement.STANDARD,
    )
    assert res.accepted
    assert res.status == QualityStatus.ACCEPTED
    assert res.score >= res.threshold


def test_broken_python_syntax_rejected() -> None:
    ev = QualityEvaluator()
    resp = "Here is code:\n```python\ndef broken(a, b\n    return a +\n```\nDone."
    res = ev.evaluate(
        "Write a Python add function",
        resp,
        TaskCategory.CODING,
        ComplexityLevel.MEDIUM,
        QualityRequirement.HIGH,
    )
    assert not res.accepted
    assert any(not c.passed and c.name == "task_validation_coding" for c in res.checks)


def test_uncertainty_and_short_response_rejected() -> None:
    ev = QualityEvaluator()
    res = ev.evaluate(
        "Explain why distributed consensus requires quorum.",
        "I am not sure and as an AI I cannot determine this.",
        TaskCategory.REASONING,
        ComplexityLevel.MEDIUM,
        QualityRequirement.STANDARD,
    )
    assert not res.accepted
    assert "explicit_inability" in res.uncertainty_indicators
    assert "ai_refusal" in res.uncertainty_indicators


def test_repetitive_loop_rejected() -> None:
    ev = QualityEvaluator()
    resp = " ".join(["repeat word loop"] * 40)
    res = ev.evaluate(
        "Explain photosynthesis",
        resp,
        TaskCategory.GENERAL,
        ComplexityLevel.LOW,
        QualityRequirement.STANDARD,
    )
    assert not res.accepted
    assert any(not c.passed and c.name == "non_repetitive" for c in res.checks)


def test_buggy_python_assertion_fails_runtime_check() -> None:
    """Reproduces the real qwen2.5:0.5b palindrome bug that previously scored 1.000."""
    ev = QualityEvaluator()
    resp = (
        "Here is a palindrome function:\n\n"
        "```python\n"
        "def is_valid_palindrome(s):\n"
        "    cleaned = ''.join(c.lower() if c.isalnum() else ' ' for c in s)\n"
        "    return cleaned == cleaned[::-1]\n\n"
        "assert is_valid_palindrome('A man, a plan, a canal: Panama') == True\n"
        "```\n"
        "It runs in O(n) time."
    )
    res = ev.evaluate(
        "Write a Python palindrome function with assertions",
        resp,
        TaskCategory.CODING,
        ComplexityLevel.MEDIUM,
        QualityRequirement.STANDARD,
    )
    assert not res.accepted
    assert any("AssertionError" in c.detail for c in res.checks)


def test_missing_numbered_sections_rejected_even_with_subheadings() -> None:
    """Reproduces qwen2.5:0.5b getting cut off inside section 1 with #### subheadings."""
    ev = QualityEvaluator()
    prompt = (
        "Compare SQLite and PostgreSQL:\n"
        "1. First, analyze concurrency and durability.\n"
        "2. Second, evaluate memory and energy trade-offs.\n"
        "3. Third, explain migration criteria."
    )
    resp = (
        "### 1. Concurrency and Durability\n"
        "#### Concurrency:\nSQLite uses a single file for concurrent access.\n"
        "#### Write Durability:\nSQLite is durable and resilient to crashes.\n"
        "#### Failure Modes:\nIf a failure occurs in the database file, it will"
    )
    res = ev.evaluate(
        prompt,
        resp,
        TaskCategory.ANALYSIS,
        ComplexityLevel.HIGH,
        QualityRequirement.HIGH,
        done_reason="length",
    )
    assert not res.accepted
    assert any(not c.passed and c.name == "subtask_coverage" for c in res.checks)
    assert any(not c.passed and c.name == "completeness" for c in res.checks)

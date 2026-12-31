"""Verifiable ground-truth evaluation dataset & deterministic graders for GreenAgent.

Provides 30 objective problems (10 Math exact-match, 10 Python unit-test Coding,
10 Multiple-Choice Reasoning) with binary 0/1 correctness grading — NO heuristic
formatting scores.

Every coding test executes inside an isolated subprocess (`python -I -S -c`) with
a strict timeout. Problems are balanced across easy, medium, and hard tiers so
model capability gaps (e.g., 0.5B vs 3B vs 7B) are clearly measurable.
"""

from __future__ import annotations

import math
import re
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Literal

Domain = Literal["math", "coding", "mcq"]
Difficulty = Literal["easy", "medium", "hard"]


@dataclass(frozen=True)
class EvalProblem:
    problem_id: str
    domain: Domain
    difficulty: Difficulty
    prompt: str
    # Domain-specific ground truth
    expected_number: float | None = None
    number_tolerance: float = 1e-2
    test_code: str | None = None
    expected_choice: str | None = None  # "A" | "B" | "C" | "D"
    description: str = ""
    grader_label: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)


SYSTEM_CONCISE_MATH = (
    "Solve the math problem concisely. End your response with the exact line: "
    "FINAL_ANSWER: <number> (digits only, no units or commas)."
)
SYSTEM_CONCISE_CODING = (
    "Write ONLY a single clean Python code block (```python ... ```) implementing "
    "the requested function or class with no extra commentary."
)
SYSTEM_CONCISE_MCQ = (
    "Analyze briefly and end your response with the exact line: "
    "FINAL_ANSWER: <letter> (where <letter> is A, B, C, or D)."
)


def system_prompt_for_domain(domain: Domain) -> str:
    if domain == "math":
        return SYSTEM_CONCISE_MATH
    if domain == "coding":
        return SYSTEM_CONCISE_CODING
    return SYSTEM_CONCISE_MCQ


EVAL_PROBLEMS: list[EvalProblem] = [
    # ── MATH (10: 3 easy, 4 medium, 3 hard) ──────────────────────────────────
    EvalProblem(
        problem_id="math_e1",
        domain="math",
        difficulty="easy",
        prompt="A store sells notebooks for $4 each. If Maya buys 7 notebooks and pays with a $50 bill, how many dollars in change should she receive?",
        expected_number=22.0,
        description="Simple multiplication & subtraction",
        grader_label="Exact numeric = 22",
    ),
    EvalProblem(
        problem_id="math_e2",
        domain="math",
        difficulty="easy",
        prompt="A laptop draws 30 W continuously for 5 hours. How many watt-hours (Wh) of energy does it consume?",
        expected_number=150.0,
        description="Basic power × time",
        grader_label="Exact numeric = 150",
    ),
    EvalProblem(
        problem_id="math_e3",
        domain="math",
        difficulty="easy",
        prompt="If a train travels 240 km in 3 hours at constant speed, what is its average speed in km/h?",
        expected_number=80.0,
        description="Distance / time",
        grader_label="Exact numeric = 80",
    ),
    EvalProblem(
        problem_id="math_m1",
        domain="math",
        difficulty="medium",
        prompt="A server draws 120 W while running continuously for 4 hours. At a grid carbon intensity of 670 gCO2/kWh, how many grams of CO2 are emitted?",
        expected_number=321.6,
        number_tolerance=0.2,
        description="Unit conversion + carbon intensity",
        grader_label="Exact numeric = 321.6 (±0.2)",
    ),
    EvalProblem(
        problem_id="math_m2",
        domain="math",
        difficulty="medium",
        prompt="An item originally costs $80. Its price is increased by 25% and then discounted by 20%. What is the final price in dollars?",
        expected_number=80.0,
        description="Sequential percentage change",
        grader_label="Exact numeric = 80",
    ),
    EvalProblem(
        problem_id="math_m3",
        domain="math",
        difficulty="medium",
        prompt="A tank fills at 12 liters/minute and leaks at 4 liters/minute. Starting empty, how many minutes does it take to reach 180 liters?",
        expected_number=22.5,
        number_tolerance=0.05,
        description="Net rate problem",
        grader_label="Exact numeric = 22.5",
    ),
    EvalProblem(
        problem_id="math_m4",
        domain="math",
        difficulty="medium",
        prompt="A classroom has 30 students. 18 take Python, 15 take Statistics, and 8 take both. How many students take neither subject?",
        expected_number=5.0,
        description="Inclusion-exclusion principle",
        grader_label="Exact numeric = 5",
    ),
    EvalProblem(
        problem_id="math_h1",
        domain="math",
        difficulty="hard",
        prompt="A router starts with a small model costing 15 µWh that fails with probability 0.35. On failure it escalates to a large model costing 420 µWh. What is the expected total energy per request in µWh?",
        expected_number=162.0,
        number_tolerance=0.2,
        description="Expected cascade energy",
        grader_label="Exact numeric = 162.0",
    ),
    EvalProblem(
        problem_id="math_h2",
        domain="math",
        difficulty="hard",
        prompt="Two pipes A and B fill a pool together in 6 hours. Pipe A alone fills it in 10 hours. How many hours would Pipe B alone take to fill the pool?",
        expected_number=15.0,
        number_tolerance=0.05,
        description="Combined work harmonic rate",
        grader_label="Exact numeric = 15",
    ),
    EvalProblem(
        problem_id="math_h3",
        domain="math",
        difficulty="hard",
        prompt="In a sequence where a_1 = 2, a_2 = 5, and a_n = 2*a_(n-1) - a_(n-2) + 2 for n >= 3, what is the value of a_6?",
        expected_number=29.0,
        description="Second-order recurrence relation",
        grader_label="Exact numeric = 29",
    ),
    # ── CODING (10: 3 easy, 4 medium, 3 hard) ────────────────────────────────
    EvalProblem(
        problem_id="code_e1",
        domain="coding",
        difficulty="easy",
        prompt="Write a Python function `sum_evens(nums: list[int]) -> int` that returns the sum of all even integers in `nums`.",
        test_code=(
            "assert sum_evens([]) == 0\n"
            "assert sum_evens([1, 3, 5]) == 0\n"
            "assert sum_evens([2, 3, 4, -6]) == 0\n"
            "assert sum_evens([1, 2, 4, 5, 8]) == 14\n"
        ),
        description="Filter & sum even ints",
        grader_label="4 unit tests (subprocess)",
    ),
    EvalProblem(
        problem_id="code_e2",
        domain="coding",
        difficulty="easy",
        prompt="Write a Python function `count_vowels(s: str) -> int` that counts vowels (a, e, i, o, u) case-insensitively.",
        test_code=(
            "assert count_vowels('') == 0\n"
            "assert count_vowels('rhythm') == 0\n"
            "assert count_vowels('Hello World') == 3\n"
            "assert count_vowels('AEIOUaeiou') == 10\n"
        ),
        description="Case-insensitive vowel count",
        grader_label="4 unit tests (subprocess)",
    ),
    EvalProblem(
        problem_id="code_e3",
        domain="coding",
        difficulty="easy",
        prompt="Write a Python function `clamp(x: float, lo: float, hi: float) -> float` that restricts `x` to the inclusive range `[lo, hi]`.",
        test_code=(
            "assert clamp(5, 0, 10) == 5\n"
            "assert clamp(-3, 0, 10) == 0\n"
            "assert clamp(15, 0, 10) == 10\n"
            "assert clamp(0, 0, 0) == 0\n"
        ),
        description="Numeric clamping",
        grader_label="4 unit tests (subprocess)",
    ),
    EvalProblem(
        problem_id="code_m1",
        domain="coding",
        difficulty="medium",
        prompt="Write a Python function `is_valid_palindrome(s: str) -> bool` that returns True if `s` is a palindrome ignoring case and ALL non-alphanumeric characters (including spaces and punctuation).",
        test_code=(
            "assert is_valid_palindrome('A man, a plan, a canal: Panama') is True\n"
            "assert is_valid_palindrome('race a car') is False\n"
            "assert is_valid_palindrome('No \"x\" in Nixon') is True\n"
            "assert is_valid_palindrome('   !?.  ') is True\n"
            "assert is_valid_palindrome('0P') is False\n"
        ),
        description="Palindrome ignoring non-alphanumeric",
        grader_label="5 unit tests (subprocess)",
    ),
    EvalProblem(
        problem_id="code_m2",
        domain="coding",
        difficulty="medium",
        prompt="Write a Python function `merge_intervals(intervals: list[list[int]]) -> list[list[int]]` that merges all overlapping closed intervals and returns them sorted by start.",
        test_code=(
            "assert merge_intervals([]) == []\n"
            "assert merge_intervals([[1,3],[2,6],[8,10],[15,18]]) == [[1,6],[8,10],[15,18]]\n"
            "assert merge_intervals([[4,5],[1,4]]) == [[1,5]]\n"
            "assert merge_intervals([[1,2],[3,4]]) == [[1,2],[3,4]]\n"
        ),
        description="Sort & merge overlapping intervals",
        grader_label="4 unit tests (subprocess)",
    ),
    EvalProblem(
        problem_id="code_m3",
        domain="coding",
        difficulty="medium",
        prompt="Write a Python function `group_anagrams(words: list[str]) -> list[list[str]]` that groups anagrams together (case-sensitive). Order of groups and items does not matter.",
        test_code=(
            "def _norm(gs): return sorted(sorted(g) for g in gs)\n"
            "assert _norm(group_anagrams(['eat','tea','tan','ate','nat','bat'])) == _norm([['eat','tea','ate'],['tan','nat'],['bat']])\n"
            "assert _norm(group_anagrams([])) == []\n"
            "assert _norm(group_anagrams(['a'])) == [['a']]\n"
        ),
        description="Anagram grouping via canonical key",
        grader_label="3 unit tests (subprocess)",
    ),
    EvalProblem(
        problem_id="code_m4",
        domain="coding",
        difficulty="medium",
        prompt="Write a Python function `percentile(vals: list[float], p: float) -> float` using linear interpolation (0 <= p <= 100). Raise ValueError on empty `vals`.",
        test_code=(
            "assert abs(percentile([10, 20, 30, 40], 50) - 25.0) < 1e-6\n"
            "assert abs(percentile([10, 20, 30, 40], 0) - 10.0) < 1e-6\n"
            "assert abs(percentile([10, 20, 30, 40], 100) - 40.0) < 1e-6\n"
            "assert abs(percentile([10, 30], 25) - 15.0) < 1e-6\n"
            "try:\n"
            "    percentile([], 50)\n"
            "    raise AssertionError('Expected ValueError')\n"
            "except ValueError:\n"
            "    pass\n"
        ),
        description="Linear-interpolation percentile",
        grader_label="5 unit tests incl. ValueError",
    ),
    EvalProblem(
        problem_id="code_h1",
        domain="coding",
        difficulty="hard",
        prompt="Write a Python function `is_balanced_brackets(s: str) -> bool` supporting `()`, `[]`, `{}` and ignoring non-bracket characters.",
        test_code=(
            "assert is_balanced_brackets('({[a+b]})') is True\n"
            "assert is_balanced_brackets('([)]') is False\n"
            "assert is_balanced_brackets('{[}') is False\n"
            "assert is_balanced_brackets('') is True\n"
            "assert is_balanced_brackets('())(') is False\n"
        ),
        description="Stack bracket validator",
        grader_label="5 unit tests (subprocess)",
    ),
    EvalProblem(
        problem_id="code_h2",
        domain="coding",
        difficulty="hard",
        prompt="Write a Python function `coin_change(coins: list[int], amount: int) -> int` returning the minimum number of coins needed to make `amount`, or -1 if impossible. `amount == 0` returns 0.",
        test_code=(
            "assert coin_change([1, 2, 5], 11) == 3\n"
            "assert coin_change([2], 3) == -1\n"
            "assert coin_change([1], 0) == 0\n"
            "assert coin_change([1, 3, 4], 6) == 2\n"
            "assert coin_change([2, 5, 10, 1], 27) == 4\n"
        ),
        description="Dynamic programming coin change",
        grader_label="5 unit tests (greedy traps)",
    ),
    EvalProblem(
        problem_id="code_h3",
        domain="coding",
        difficulty="hard",
        prompt="Write a Python function `lru_eviction(capacity: int, ops: list[tuple]) -> list` processing `('put', k, v)` and `('get', k)` operations and returning the list of results from each `'get'` (returning `-1` on miss).",
        test_code=(
            "ops = [('put',1,1),('put',2,2),('get',1),('put',3,3),('get',2),('put',4,4),('get',1),('get',3),('get',4)]\n"
            "assert lru_eviction(2, ops) == [1, -1, -1, 3, 4]\n"
            "assert lru_eviction(1, [('put',1,10),('put',1,20),('get',1),('put',2,30),('get',1),('get',2)]) == [20, -1, 30]\n"
        ),
        description="OrderedDict / LRU cache simulation",
        grader_label="2 full sequence tests",
    ),
    # ── MCQ REASONING (10: 3 easy, 4 medium, 3 hard) ─────────────────────────
    EvalProblem(
        problem_id="mcq_e1",
        domain="mcq",
        difficulty="easy",
        prompt="Which gas is most abundant in Earth's atmosphere?\nA) Oxygen\nB) Nitrogen\nC) Carbon dioxide\nD) Argon",
        expected_choice="B",
        description="Earth science recall",
        grader_label="Exact choice = B",
    ),
    EvalProblem(
        problem_id="mcq_e2",
        domain="mcq",
        difficulty="easy",
        prompt="What is the worst-case time complexity of binary search on a sorted array of size n?\nA) O(1)\nB) O(log n)\nC) O(n)\nD) O(n log n)",
        expected_choice="B",
        description="Algorithms complexity",
        grader_label="Exact choice = B",
    ),
    EvalProblem(
        problem_id="mcq_e3",
        domain="mcq",
        difficulty="easy",
        prompt="Which unit measures electrical energy (not instantaneous power)?\nA) Watt (W)\nB) Volt (V)\nC) Kilowatt-hour (kWh)\nD) Ampere (A)",
        expected_choice="C",
        description="Energy vs power units",
        grader_label="Exact choice = C",
    ),
    EvalProblem(
        problem_id="mcq_m1",
        domain="mcq",
        difficulty="medium",
        prompt="A fair coin is tossed 3 times. What is the probability of getting at least 2 heads?\nA) 1/4\nB) 3/8\nC) 1/2\nD) 5/8",
        expected_choice="C",
        description="Binomial probability",
        grader_label="Exact choice = C",
    ),
    EvalProblem(
        problem_id="mcq_m2",
        domain="mcq",
        difficulty="medium",
        prompt="In SQLite with WAL (Write-Ahead Logging) mode enabled, which statement is TRUE?\nA) Multiple concurrent writers can modify different rows simultaneously\nB) Readers do not block writers, and writers do not block readers\nC) Durability requires disabling fsync entirely\nD) WAL eliminates the need for any database file locks",
        expected_choice="B",
        description="Database concurrency",
        grader_label="Exact choice = B",
    ),
    EvalProblem(
        problem_id="mcq_m3",
        domain="mcq",
        difficulty="medium",
        prompt="If A implies B, and B is FALSE, which conclusion is logically guaranteed?\nA) A is TRUE\nB) A is FALSE\nC) Both A and B are TRUE\nD) Nothing can be concluded about A",
        expected_choice="B",
        description="Modus tollens logic",
        grader_label="Exact choice = B",
    ),
    EvalProblem(
        problem_id="mcq_m4",
        domain="mcq",
        difficulty="medium",
        prompt="A grid's carbon intensity drops from 600 gCO2/kWh to 300 gCO2/kWh while server energy stays constant. How does emissions change?\nA) Drops by 25%\nB) Drops by 50%\nC) Drops by 75%\nD) Remains unchanged",
        expected_choice="B",
        description="Linear carbon scaling",
        grader_label="Exact choice = B",
    ),
    EvalProblem(
        problem_id="mcq_h1",
        domain="mcq",
        difficulty="hard",
        prompt="A disease affects 1% of people. A test has 99% sensitivity (true positive) and 99% specificity (true negative). Roughly what is the probability someone who tests positive actually has the disease?\nA) ~1%\nB) ~50%\nC) ~90%\nD) ~99%",
        expected_choice="B",
        description="Bayes base-rate fallacy",
        grader_label="Exact choice = B",
    ),
    EvalProblem(
        problem_id="mcq_h2",
        domain="mcq",
        difficulty="hard",
        prompt="A cascade routes to a small model costing E_s, escalating on failure (prob p) to a large model costing E_l. Routing directly to the medium model costs E_m. When is starting small strictly LOWER expected energy than going directly to medium?\nA) When p < (E_m - E_s) / E_l\nB) When p > (E_m - E_s) / E_l\nC) When p < E_s / E_m\nD) Always, since E_s < E_m",
        expected_choice="A",
        description="Analytical break-even routing",
        grader_label="Exact choice = A",
    ),
    EvalProblem(
        problem_id="mcq_h3",
        domain="mcq",
        difficulty="hard",
        prompt="If Alice says 'Bob is lying', Bob says 'Carol is lying', and Carol says 'Alice and Bob are both lying', who is telling the truth?\nA) Alice only\nB) Bob only\nC) Carol only\nD) None of them",
        expected_choice="B",
        description="Knights & knaves puzzle",
        grader_label="Exact choice = B",
    ),
]


EVAL_SUITES: dict[str, tuple[str, str, list[EvalProblem]]] = {
    "quick_12": (
        "Quick Matrix (12 problems)",
        "4 Math + 4 Coding + 4 MCQ (balanced easy/medium/hard). Fast verifiable run (~6–12 min on CPU for 3 models).",
        [
            p for p in EVAL_PROBLEMS
            if p.problem_id in {
                "math_e1", "math_m1", "math_h1", "math_h2",
                "code_e1", "code_m1", "code_m2", "code_h2",
                "mcq_e2", "mcq_m2", "mcq_h1", "mcq_h2",
            }
        ],
    ),
    "standard_21": (
        "Standard Matrix (21 problems)",
        "7 Math + 7 Coding + 7 MCQ across easy/medium/hard. Strong sample size for Pareto curves & Efficiency Gap.",
        [
            p for p in EVAL_PROBLEMS
            if p.problem_id in {
                "math_e1", "math_e2", "math_m1", "math_m2", "math_m4", "math_h1", "math_h2",
                "code_e1", "code_e2", "code_m1", "code_m2", "code_m4", "code_h1", "code_h2",
                "mcq_e1", "mcq_e2", "mcq_m1", "mcq_m2", "mcq_m3", "mcq_h1", "mcq_h2",
            }
        ],
    ),
    "full_30": (
        "Full Paper Matrix (30 problems)",
        "All 10 Math + 10 Coding + 10 MCQ problems. Publication-grade dataset with bootstrap 95% CIs & LOO-CV.",
        list(EVAL_PROBLEMS),
    ),
}


# ── Deterministic Graders (0/1 Binary Ground Truth) ──────────────────────────

_FINAL_NUM_RE = re.compile(r"FINAL_ANSWER\s*:\s*\$?\s*(-?\d+(?:,\d{3})*(?:\.\d+)?)", re.IGNORECASE)
_ANY_NUM_RE = re.compile(r"-?\d+(?:,\d{3})*(?:\.\d+)?")
_FINAL_MCQ_RE = re.compile(r"FINAL_ANSWER\s*:\s*\(?([ABCD])\)?\b", re.IGNORECASE)
_LAST_MCQ_RE = re.compile(r"(?:answer(?:\s+is)?|correct(?:\s+option|\s+answer)?(?:\s+is)?)\s*[:\-]?\s*\(?([ABCD])\)?\b", re.IGNORECASE)
_CODE_BLOCK_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)


def grade_math(response_text: str | None, problem: EvalProblem) -> tuple[bool, str]:
    if not response_text or not response_text.strip():
        return False, "Empty response."
    assert problem.expected_number is not None

    match = _FINAL_NUM_RE.search(response_text)
    if match:
        raw = match.group(1).replace(",", "")
        src = "FINAL_ANSWER tag"
    else:
        nums = _ANY_NUM_RE.findall(response_text)
        if not nums:
            return False, f"No numeric answer found (expected {problem.expected_number})."
        raw = nums[-1].replace(",", "")
        src = "last number fallback"

    try:
        pred = float(raw)
    except ValueError:
        return False, f"Could not parse '{raw}' as number."

    ok = math.isfinite(pred) and abs(pred - problem.expected_number) <= problem.number_tolerance
    if ok:
        return True, f"PASS: extracted {pred:g} ({src}) == {problem.expected_number:g}."
    return False, f"FAIL: extracted {pred:g} ({src}), expected {problem.expected_number:g} (±{problem.number_tolerance})."


def grade_coding(response_text: str | None, problem: EvalProblem, timeout_s: float = 3.0) -> tuple[bool, str]:
    if not response_text or not response_text.strip():
        return False, "Empty response."
    assert problem.test_code is not None

    blocks = _CODE_BLOCK_RE.findall(response_text)
    code = blocks[-1].strip() if blocks else response_text.strip()
    harness = f"{code}\n\n# --- Hidden Unit Tests ---\n{problem.test_code}\n"

    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-c", harness],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, f"FAIL: unit tests timed out after {timeout_s:.1f}s."
    except Exception as exc:
        return False, f"FAIL: sandbox error ({type(exc).__name__}: {exc})."

    if proc.returncode == 0:
        return True, "PASS: all hidden unit tests passed (exit code 0)."
    lines = [ln.strip() for ln in (proc.stderr or "").splitlines() if ln.strip()]
    err_summary = lines[-1] if lines else f"exit code {proc.returncode}"
    return False, f"FAIL: {err_summary}"


def grade_mcq(response_text: str | None, problem: EvalProblem) -> tuple[bool, str]:
    if not response_text or not response_text.strip():
        return False, "Empty response."
    assert problem.expected_choice is not None

    match = _FINAL_MCQ_RE.search(response_text)
    if match:
        pred = match.group(1).upper()
        src = "FINAL_ANSWER tag"
    else:
        hits = _LAST_MCQ_RE.findall(response_text)
        if hits:
            pred = hits[-1].upper()
            src = "answer phrase"
        else:
            bare = re.findall(r"\b([ABCD])\b", response_text.strip())
            if not bare:
                return False, f"No option A/B/C/D found (expected {problem.expected_choice})."
            pred = bare[-1].upper()
            src = "last option fallback"

    ok = pred == problem.expected_choice.upper()
    if ok:
        return True, f"PASS: predicted {pred} ({src}) == {problem.expected_choice}."
    return False, f"FAIL: predicted {pred} ({src}), expected {problem.expected_choice}."


def grade_problem(response_text: str | None, problem: EvalProblem) -> tuple[bool, str]:
    if problem.domain == "math":
        return grade_math(response_text, problem)
    if problem.domain == "coding":
        return grade_coding(response_text, problem)
    return grade_mcq(response_text, problem)

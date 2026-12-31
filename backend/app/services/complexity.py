"""Lightweight, explainable rule-based complexity classifier.

Avoids invoking an LLM for classification so routing overhead remains
sub-millisecond and consumes negligible energy.
"""

from __future__ import annotations

import re

from app.schemas import ComplexityFeatures, ComplexityLevel, ComplexityResult, TaskCategory

CATEGORY_BASE_WEIGHTS: dict[TaskCategory, float] = {
    TaskCategory.GENERAL: 0.10,
    TaskCategory.SUMMARIZATION: 0.14,
    TaskCategory.QA: 0.10,
    TaskCategory.WRITING: 0.18,
    TaskCategory.CODING: 0.34,
    TaskCategory.MATH: 0.36,
    TaskCategory.REASONING: 0.38,
    TaskCategory.ANALYSIS: 0.35,
}

_CODING_PATTERNS = re.compile(
    r"\b(code|python|javascript|typescript|java|c\+\+|rust|sql|bash|powershell|"
    r"function|class|algorithm|api|endpoint|bug|debug|refactor|unittest|pytest|"
    r"regex|json|yaml|html|css|react|fastapi|docker|complexity|big-o|o\(n)\b|```",
    re.IGNORECASE,
)

_MATH_PATTERNS = re.compile(
    r"\b(calculate|compute|solve|equation|integral|derivative|matrix|vector|"
    r"probability|statistics|theorem|proof|algebra|geometry|calculus|optimize|"
    r"eigenvalue|polynomial|logarithm|factorial|modulo|variance|regression|"
    r"kwh|gco2|emissions?|watts?|grams?|percent|percentage|ratio|rate|hours?|seconds?)\b|"
    r"[=+\-*/^]{1,2}\s*\d|\d\s*[+\-*/^]\s*\d|\b\d+\s*(?:w|kw|kwh|mw|g|kg|ms|s|h|hrs?|hours?)\b",
    re.IGNORECASE,
)

_REASONING_PATTERNS = re.compile(
    r"\b(why|explain why|compare|contrast|trade-?off|evaluate|critique|analyze|"
    r"deduce|infer|justify|reason|hypothesis|counterargument|pros and cons|"
    r"implications|causal|edge cases?|failure modes?|architecture|design)\b",
    re.IGNORECASE,
)

_MULTI_STEP_PATTERNS = re.compile(
    r"\b(step[- ]by[- ]step|first|second|third|then|finally|moreover|additionally|"
    r"furthermore|in addition|break down|roadmap|plan|pipeline|workflow|stages|"
    r"multiple|constraints|requirements)\b",
    re.IGNORECASE,
)

_SUBTASK_MARKER = re.compile(
    r"(?:^|\n)\s*(?:\d+[\.\)]|[-*•])\s+\S",
    re.MULTILINE,
)

_CATEGORY_KEYWORDS: list[tuple[TaskCategory, re.Pattern[str]]] = [
    (TaskCategory.CODING, _CODING_PATTERNS),
    (TaskCategory.MATH, _MATH_PATTERNS),
    (TaskCategory.SUMMARIZATION, re.compile(r"\b(summarize|summary|tldr|tl;dr|condense|key takeaways)\b", re.I)),
    (TaskCategory.ANALYSIS, re.compile(r"\b(analyze|analysis|compare|contrast|evaluate|benchmark|trade-?off|audit)\b", re.I)),
    (TaskCategory.REASONING, re.compile(r"\b(prove|deduce|infer|logic puzzle|riddle|step[- ]by[- ]step|justify|why does)\b", re.I)),
    (TaskCategory.WRITING, re.compile(r"\b(write an email|essay|blog post|draft|story|poem|rewrite|copyedit|report)\b", re.I)),
    (TaskCategory.QA, re.compile(r"^\s*(what|who|when|where|which|is|are|can|does|define|list)\b", re.I)),
]


def infer_category(prompt: str) -> TaskCategory:
    """Infer a coarse task category using lightweight regex heuristics."""
    best_cat = TaskCategory.GENERAL
    best_hits = 0
    for cat, pattern in _CATEGORY_KEYWORDS:
        hits = len(pattern.findall(prompt))
        if hits > best_hits:
            best_hits = hits
            best_cat = cat
    return best_cat


def _count_subtasks(prompt: str) -> int:
    list_items = len(_SUBTASK_MARKER.findall(prompt))
    question_marks = prompt.count("?")
    and_clauses = len(re.findall(r"\b(?:also|additionally|and then|plus|as well as)\b", prompt, re.I))
    return max(1, list_items + max(0, question_marks - 1) + and_clauses)


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


class ComplexityClassifier:
    """Deterministic, explainable complexity estimator producing LOW / MEDIUM / HIGH."""

    LOW_THRESHOLD = 0.32
    HIGH_THRESHOLD = 0.58

    def classify(
        self,
        prompt: str,
        category: TaskCategory | None = None,
    ) -> tuple[ComplexityResult, TaskCategory, bool]:
        """Classify task prompt complexity before inference.

        Returns `(ComplexityResult, resolved_category, category_was_inferred)`.
        """
        cleaned = prompt.strip()
        category_inferred = category is None
        resolved_category = category if category is not None else infer_category(cleaned)

        chars = len(cleaned)
        words = len(cleaned.split())
        est_tokens = max(1, round(chars / 4))
        sentences = max(1, len([s for s in re.split(r"[.!?\n]+", cleaned) if s.strip()]))
        subtasks = _count_subtasks(cleaned)

        coding_hits = len(_CODING_PATTERNS.findall(cleaned))
        math_hits = len(_MATH_PATTERNS.findall(cleaned))
        reasoning_hits = len(_REASONING_PATTERNS.findall(cleaned))
        multi_step_hits = len(_MULTI_STEP_PATTERNS.findall(cleaned))

        # Normalize domain signals into [0, 1]
        code_score = _clamp01(coding_hits / 4.0)
        math_score = _clamp01(math_hits / 4.0)
        reasoning_score = _clamp01(reasoning_hits / 4.0)
        multi_step_score = _clamp01((multi_step_hits + max(0, subtasks - 1)) / 5.0)

        # Length contribution saturates smoothly around ~350 words
        length_score = _clamp01(words / 220.0)
        subtask_score = _clamp01((subtasks - 1) / 4.0)
        category_weight = CATEGORY_BASE_WEIGHTS.get(resolved_category, 0.10)

        # Weighted combination tuned so trivial factual QA -> LOW, typical coding/math/drafting -> MEDIUM,
        # multi-part technical analysis / complex math / architecture -> HIGH.
        raw_score = (
            0.20 * length_score
            + 0.14 * subtask_score
            + 0.24 * code_score
            + 0.22 * math_score
            + 0.20 * reasoning_score
            + 0.14 * multi_step_score
            + 0.42 * category_weight
        )

        # Short, single-sentence factual prompts shouldn't accidentally jump to HIGH
        if words <= 18 and subtasks == 1 and coding_hits <= 1 and math_hits <= 1 and reasoning_hits <= 1:
            raw_score = min(raw_score, 0.31 if resolved_category in {TaskCategory.GENERAL, TaskCategory.QA, TaskCategory.SUMMARIZATION} else 0.45)

        # Clear technical coding/math requests should at least reach MEDIUM
        if resolved_category in {TaskCategory.CODING, TaskCategory.MATH} and (code_score >= 0.5 or math_score >= 0.5):
            raw_score = max(raw_score, 0.38)
        # Multi-subtask analysis / reasoning / coding prompts with 3+ numbered parts reach HIGH
        if (
            resolved_category in {TaskCategory.ANALYSIS, TaskCategory.REASONING, TaskCategory.CODING}
            and subtasks >= 3
            and (reasoning_score >= 0.25 or multi_step_score >= 0.4)
        ):
            raw_score = max(raw_score, 0.60)

        score = round(_clamp01(raw_score), 4)

        if score < self.LOW_THRESHOLD:
            level = ComplexityLevel.LOW
        elif score < self.HIGH_THRESHOLD:
            level = ComplexityLevel.MEDIUM
        else:
            level = ComplexityLevel.HIGH

        features = ComplexityFeatures(
            prompt_chars=chars,
            prompt_words=words,
            estimated_input_tokens=est_tokens,
            sentence_count=sentences,
            subtask_count=subtasks,
            code_signal_score=round(code_score, 3),
            math_signal_score=round(math_score, 3),
            reasoning_signal_score=round(reasoning_score, 3),
            multi_step_signal_score=round(multi_step_score, 3),
            category_weight=round(category_weight, 3),
        )

        reasons: list[str] = [
            f"{words} words (~{est_tokens} est. tokens)",
            f"category={resolved_category.value}" + (" (inferred)" if category_inferred else ""),
        ]
        if subtasks > 1:
            reasons.append(f"{subtasks} detected subtasks")
        if code_score > 0:
            reasons.append(f"coding signal {code_score:.2f}")
        if math_score > 0:
            reasons.append(f"math signal {math_score:.2f}")
        if reasoning_score > 0:
            reasons.append(f"reasoning signal {reasoning_score:.2f}")
        if multi_step_score > 0:
            reasons.append(f"multi-step signal {multi_step_score:.2f}")

        explanation = (
            f"Classified as {level.value.upper()} (score={score:.2f}) based on: "
            + ", ".join(reasons)
            + "."
        )

        result = ComplexityResult(
            score=score,
            level=level,
            features=features,
            explanation=explanation,
        )
        return result, resolved_category, category_inferred

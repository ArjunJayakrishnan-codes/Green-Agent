"""Lightweight, explainable quality evaluation and escalation decision logic.

IMPORTANT LIMITATION:
Heuristic checks measure completeness, structural validity, task-specific cues,
and uncertainty/refusal language. They DO NOT guarantee semantic correctness,
factual accuracy, or runtime correctness of generated code.
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys

from app.schemas import (
    ComplexityLevel,
    QualityCheckDetail,
    QualityEvaluation,
    QualityRequirement,
    QualityStatus,
    TaskCategory,
)

QUALITY_THRESHOLDS: dict[QualityRequirement, float] = {
    QualityRequirement.LOW: 0.50,
    QualityRequirement.STANDARD: 0.65,
    QualityRequirement.HIGH: 0.78,
    QualityRequirement.STRICT: 0.88,
}

_UNCERTAINTY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("explicit_inability", re.compile(r"\b(i cannot|i can't|i am unable|i do not know|i don't know|not sure|cannot determine)\b", re.I)),
    ("ai_refusal", re.compile(r"\b(as an ai|as a language model|i don't have access to)\b", re.I)),
    ("hedging", re.compile(r"\b(i guess|possibly wrong|might be incorrect|take this with a grain of salt|no guarantee)\b", re.I)),
    ("placeholder_marker", re.compile(r"\b(TODO|FIXME|placeholder|\[insert .+?\]|\.\.\.\s*rest of)\b", re.I)),
]

_CODE_BLOCK_RE = re.compile(r"```(?:[a-zA-Z0-9_+\-]*)\n(.*?)```", re.DOTALL)
_INLINE_PYTHON_RE = re.compile(r"\b(def\s+\w+\s*\(|class\s+\w+[:\(]|import\s+\w+|return\s+)")
_MATH_ANSWER_RE = re.compile(r"(=|≈|therefore|thus|answer is|result is|solution is|\b\d+(?:\.\d+)?\b)", re.I)
_REASONING_STRUCTURE_RE = re.compile(r"\b(because|therefore|however|first|second|step\s*\d|trade-?off|conclusion|summary)\b", re.I)
_ERROR_ECHO_RE = re.compile(r"^(error:|exception:|traceback \(most recent call last\):)", re.I)


def _run_python_block_safely(code: str, timeout_s: float = 3.0) -> tuple[bool, str]:
    """Execute a generated Python code block in an isolated subprocess (no network/site).

    Verifies that self-contained code and any included assertions actually run
    without SyntaxError, NameError, AssertionError, or runtime exceptions.
    Skips blocks that import third-party web frameworks (e.g. FastAPI) that require
    a server runtime.
    """
    lowered = code.lower()
    skip_markers = ("fastapi", "uvicorn", "flask", "django", "requests", "httpx", "sqlalchemy", "input(")
    if any(m in lowered for m in skip_markers):
        return True, "Skipped runtime execution (framework/interactive code)."

    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-c", code],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, f"Python execution timed out after {timeout_s:.1f}s (possible infinite loop)."
    except Exception as exc:
        return True, f"Execution check unavailable: {type(exc).__name__}"

    if proc.returncode == 0:
        return True, "Python code block executed cleanly (exit code 0)."
    err_lines = [ln.strip() for ln in (proc.stderr or "").splitlines() if ln.strip()]
    summary = err_lines[-1] if err_lines else f"exit code {proc.returncode}"
    return False, f"Python execution failed: {summary}"


def get_quality_threshold(requirement: QualityRequirement) -> float:
    return QUALITY_THRESHOLDS[requirement]


class QualityEvaluator:
    """Evaluates whether an LLM response satisfies lightweight quality criteria."""

    def evaluate(
        self,
        prompt: str,
        response_text: str | None,
        category: TaskCategory,
        complexity: ComplexityLevel,
        quality_requirement: QualityRequirement,
        done_reason: str | None = None,
        expected_substrings: list[str] | None = None,
    ) -> QualityEvaluation:
        threshold = get_quality_threshold(quality_requirement)
        checks: list[QualityCheckDetail] = []
        uncertainty_hits: list[str] = []

        if response_text is None or not response_text.strip():
            return QualityEvaluation(
                accepted=False,
                status=QualityStatus.REJECTED,
                score=0.0,
                threshold=threshold,
                reason="Model returned an empty or whitespace-only response.",
                checks=[
                    QualityCheckDetail(
                        name="non_empty",
                        passed=False,
                        score=0.0,
                        detail="Response was empty.",
                    )
                ],
                uncertainty_indicators=[],
            )

        text = response_text.strip()
        words = text.split()
        word_count = len(words)

        # 1. Non-empty & invalid response check
        looks_like_error = bool(_ERROR_ECHO_RE.match(text)) and word_count < 30
        if looks_like_error:
            checks.append(
                QualityCheckDetail(
                    name="valid_response",
                    passed=False,
                    score=0.1,
                    detail="Response appears to be a raw error or traceback.",
                )
            )
        else:
            checks.append(
                QualityCheckDetail(
                    name="valid_response",
                    passed=True,
                    score=1.0,
                    detail="Response is non-empty and not a raw error message.",
                )
            )

        # 2. Completeness / length relative to complexity & category
        if category == TaskCategory.SUMMARIZATION:
            min_words = 12
        elif category == TaskCategory.QA and complexity == ComplexityLevel.LOW:
            min_words = 4
        elif complexity == ComplexityLevel.LOW:
            min_words = 8
        elif complexity == ComplexityLevel.MEDIUM:
            min_words = 25
        else:
            min_words = 50

        if word_count >= min_words:
            comp_score = 1.0
            comp_passed = True
            comp_detail = f"{word_count} words meets minimum target ({min_words})."
        else:
            comp_score = round(max(0.1, word_count / float(min_words)), 3)
            comp_passed = False
            comp_detail = f"{word_count} words is below minimum target ({min_words}) for {complexity.value} {category.value}."

        # Detect obvious truncation (unclosed code fence, early cutoff, or mid-sentence stop at token cap)
        unclosed_fence = text.count("```") % 2 != 0
        hit_length_short = done_reason == "length" and word_count < max(min_words * 2, 120)
        ended_mid_sentence = (
            done_reason == "length"
            and len(text) > 0
            and text[-1] not in ".!?`:)\"]}>"
        )
        truncated = unclosed_fence or hit_length_short or ended_mid_sentence
        if truncated:
            comp_score = round(comp_score * 0.55, 3)
            comp_passed = False
            if unclosed_fence:
                comp_detail += " Detected unclosed code fence."
            elif ended_mid_sentence:
                comp_detail += " Cut off mid-sentence at token budget limit."
            else:
                comp_detail += " Cut off before reaching expected length."
        elif done_reason == "length":
            comp_detail += " Reached max token budget (ended cleanly)."

        checks.append(
            QualityCheckDetail(
                name="completeness",
                passed=comp_passed,
                score=comp_score,
                detail=comp_detail,
            )
        )

        # 3. Repetition / degenerate loop detection
        rep_score = 1.0
        rep_passed = True
        rep_detail = "No degenerate repetition detected."
        if word_count >= 20:
            unique_ratio = len({w.lower() for w in words}) / float(word_count)
            if unique_ratio < 0.25:
                rep_score = 0.2
                rep_passed = False
                rep_detail = f"Very low lexical diversity ({unique_ratio:.2f}), suggesting repetitive loop."
            elif unique_ratio < 0.38:
                rep_score = 0.65
                rep_detail = f"Moderate repetition detected (lexical diversity {unique_ratio:.2f})."
        checks.append(
            QualityCheckDetail(
                name="non_repetitive",
                passed=rep_passed,
                score=rep_score,
                detail=rep_detail,
            )
        )

        # 4. Task-specific structural validation
        task_score, task_passed, task_detail = self._task_specific_check(prompt, text, category)
        checks.append(
            QualityCheckDetail(
                name=f"task_validation_{category.value}",
                passed=task_passed,
                score=task_score,
                detail=task_detail,
            )
        )

        # 4b. Multi-part prompt subtask coverage check (strictly counts numbered sections 1..N,
        # NOT sub-subheadings inside section 1!)
        requested_nums = {
            int(m.group(1))
            for m in re.finditer(r"(?:^|\n)\s*(\d+)[\.\)]\s+\S", prompt)
        }
        if len(requested_nums) >= 2:
            addressed_nums = {
                int(m.group(1))
                for m in re.finditer(
                    r"(?:^|\n)\s*(?:#{1,3}\s*(?:step\s+|part\s+)?|\*\*|)(\d+)[\.\):\s]",
                    text,
                    re.IGNORECASE,
                )
                if int(m.group(1)) in requested_nums
            }
            missing_nums = sorted(requested_nums - addressed_nums)
            cov_ratio = len(addressed_nums) / float(len(requested_nums))
            if not missing_nums:
                cov_score, cov_passed = 1.0, True
                cov_detail = f"Addressed all {len(requested_nums)} numbered sections ({sorted(addressed_nums)})."
            elif cov_ratio >= 0.66:
                cov_score, cov_passed = 0.60, False
                cov_detail = f"Missed numbered section(s) {missing_nums} (addressed {sorted(addressed_nums)})."
            else:
                cov_score, cov_passed = 0.25, False
                cov_detail = f"Incomplete multi-part response: missed section(s) {missing_nums} (only addressed {sorted(addressed_nums)})."
            checks.append(
                QualityCheckDetail(
                    name="subtask_coverage",
                    passed=cov_passed,
                    score=cov_score,
                    detail=cov_detail,
                )
            )
            subtask_incomplete = not cov_passed
        else:
            subtask_incomplete = False

        # 4c. Optional verifiable ground-truth checks (used by benchmark suites for real accuracy)
        verifiable_failed = False
        if expected_substrings:
            lowered = text.lower()
            matched = [s for s in expected_substrings if s.lower() in lowered]
            missing = [s for s in expected_substrings if s.lower() not in lowered]
            ratio = len(matched) / float(len(expected_substrings))
            v_passed = len(missing) == 0
            verifiable_failed = not v_passed
            checks.append(
                QualityCheckDetail(
                    name="verifiable_accuracy",
                    passed=v_passed,
                    score=round(ratio, 3),
                    detail=(
                        f"Matched all {len(expected_substrings)} verifiable check(s): {', '.join(matched)}."
                        if v_passed
                        else f"Matched {len(matched)}/{len(expected_substrings)} verifiable check(s); missing: {', '.join(missing)}."
                    ),
                )
            )

        # 5. Uncertainty / refusal indicators
        for label, pattern in _UNCERTAINTY_PATTERNS:
            if pattern.search(text):
                uncertainty_hits.append(label)

        if not uncertainty_hits:
            conf_score = 1.0
            conf_passed = True
            conf_detail = "No uncertainty, refusal, or placeholder markers found."
        elif "explicit_inability" in uncertainty_hits or "ai_refusal" in uncertainty_hits:
            conf_score = 0.25
            conf_passed = False
            conf_detail = f"Detected refusal/inability markers: {', '.join(uncertainty_hits)}."
        else:
            conf_score = 0.6
            conf_passed = quality_requirement in {QualityRequirement.LOW, QualityRequirement.STANDARD}
            conf_detail = f"Detected hedging/placeholder markers: {', '.join(uncertainty_hits)}."

        checks.append(
            QualityCheckDetail(
                name="confidence_markers",
                passed=conf_passed,
                score=conf_score,
                detail=conf_detail,
            )
        )

        # Weighted aggregate score (normalizes dynamically when subtask/verifiable checks are present)
        base_weights = {
            "valid_response": 0.18,
            "completeness": 0.22,
            "non_repetitive": 0.13,
            f"task_validation_{category.value}": 0.22,
            "confidence_markers": 0.13,
            "subtask_coverage": 0.16,
            "verifiable_accuracy": 0.40,
        }
        total_w = sum(base_weights.get(c.name, 0.10) for c in checks)
        final_score = round(sum(base_weights.get(c.name, 0.10) * c.score for c in checks) / max(0.01, total_w), 4)

        has_refusal = (
            "explicit_inability" in uncertainty_hits
            or "ai_refusal" in uncertainty_hits
        )
        refusal_failure = has_refusal and (
            word_count < 25 or quality_requirement != QualityRequirement.LOW
        )
        code_exec_failed = any(
            c.name.startswith("task_validation_coding") and not c.passed and "execution failed" in c.detail.lower()
            for c in checks
        )
        critical_failure = (
            looks_like_error
            or (not rep_passed)
            or refusal_failure
            or verifiable_failed
            or code_exec_failed
            or subtask_incomplete
            or (truncated and quality_requirement != QualityRequirement.LOW)
        )
        accepted = (not critical_failure) and (final_score >= threshold)

        failed_checks = [c for c in checks if not c.passed]
        if accepted:
            status = QualityStatus.ACCEPTED
            reason = f"Quality score {final_score:.2f} met threshold {threshold:.2f}."
        else:
            status = QualityStatus.REJECTED
            if failed_checks:
                issues = "; ".join(f"{c.name}: {c.detail}" for c in failed_checks)
                reason = (
                    f"Quality score {final_score:.2f} below threshold {threshold:.2f} "
                    f"({issues})"
                )
            else:
                reason = (
                    f"Quality score {final_score:.2f} below threshold {threshold:.2f} "
                    f"for {quality_requirement.value} requirement."
                )

        return QualityEvaluation(
            accepted=accepted,
            status=status,
            score=final_score,
            threshold=threshold,
            reason=reason,
            checks=checks,
            uncertainty_indicators=uncertainty_hits,
        )

    def _task_specific_check(
        self, prompt: str, text: str, category: TaskCategory
    ) -> tuple[float, bool, str]:
        if category == TaskCategory.CODING:
            code_blocks = _CODE_BLOCK_RE.findall(text)
            if code_blocks:
                # If prompt mentions python or block starts with python keywords, check syntax via ast.parse
                wants_python = "python" in prompt.lower() or "```python" in text.lower()
                if wants_python:
                    syntax_errors = 0
                    for block in code_blocks:
                        snippet = block.strip()
                        if snippet and ("def " in snippet or "class " in snippet or "import " in snippet or "=" in snippet):
                            try:
                                ast.parse(snippet)
                            except SyntaxError:
                                syntax_errors += 1
                    if syntax_errors > 0:
                        return 0.3, False, f"Python code block failed syntax check ({syntax_errors} error(s))."
                    # Execute self-contained Python blocks (runs model's own assertions!)
                    for block in code_blocks:
                        snippet = block.strip()
                        if snippet and ("def " in snippet or "class " in snippet):
                            ok, exec_detail = _run_python_block_safely(snippet)
                            if not ok:
                                return 0.15, False, exec_detail
                            return 1.0, True, f"Contains {len(code_blocks)} code block(s). {exec_detail}"
                return 1.0, True, f"Contains {len(code_blocks)} fenced code block(s) with valid structure."
            if _INLINE_PYTHON_RE.search(text):
                return 0.72, True, "Contains inline code structures without fenced block."
            return 0.30, False, "Coding task response lacks code block or recognizable code syntax."

        if category == TaskCategory.MATH:
            matches = _MATH_ANSWER_RE.findall(text)
            if len(matches) >= 2:
                return 0.95, True, "Includes numeric expressions and derivation/result markers."
            if matches:
                return 0.65, True, "Includes partial numeric content but limited derivation."
            return 0.25, False, "Math response lacks numeric results or derivation cues."

        if category in {TaskCategory.REASONING, TaskCategory.ANALYSIS}:
            hits = len(_REASONING_STRUCTURE_RE.findall(text))
            if hits >= 2:
                return 0.95, True, f"Structured reasoning cues detected ({hits} markers)."
            if hits == 1:
                return 0.70, True, "Minimal reasoning structure detected."
            return 0.40, False, "Reasoning/analysis response lacks structured justification markers."

        if category == TaskCategory.SUMMARIZATION:
            prompt_len = max(1, len(prompt.split()))
            resp_len = len(text.split())
            if resp_len <= max(120, int(prompt_len * 1.1)):
                return 0.92, True, "Summary length is appropriately concise."
            return 0.55, False, "Summary is longer than the input prompt; may not have condensed effectively."

        # General / QA / Writing: check lexical overlap / relevance lightly
        prompt_terms = {
            w.lower().strip(".,?!:;()[]\"'")
            for w in prompt.split()
            if len(w.strip(".,?!:;()[]\"'")) >= 4
        }
        if not prompt_terms:
            return 0.85, True, "Prompt too short for topical overlap check."
        resp_lower = text.lower()
        overlap = sum(1 for t in prompt_terms if t in resp_lower) / float(len(prompt_terms))
        if overlap >= 0.20:
            return 0.90, True, f"Topical term overlap with prompt ({overlap:.0%})."
        if overlap > 0.0:
            return 0.70, True, f"Limited topical term overlap ({overlap:.0%})."
        return 0.55, False, "Response shares no key content terms with prompt."

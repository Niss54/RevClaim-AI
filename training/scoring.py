"""Deterministic response-plan scoring. These metrics do not measure natural speech."""
import json
import math
from collections import Counter
from typing import Any
from training.common import canonical_json, validate_response

METRIC_KEYS = (
    "schema_valid",
    "intent_correct",
    "action_correct",
    "slots_exact",
    "facts_exact",
    "tool_exact",
    "clarification_correct",
    "action_allowed",
)


def score_prediction(raw: str, target: dict[str, Any], *, facts: dict[str, Any], allowed: list[str]) -> dict[str, Any]:
    def reject_nonfinite(value):
        raise ValueError("nonfinite_prediction")

    try:
        plan = json.loads(raw, parse_constant=reject_nonfinite)
        canonical_json(plan)
    except (RecursionError, ValueError, TypeError):
        plan = None
    errors = validate_response(plan, language=target["language"], allowed=allowed, facts=facts)
    if isinstance(plan, dict) and plan.get("turn_id") != target["turn_id"]:
        errors.append("turn_id_mismatch")
    p = plan if isinstance(plan, dict) else {}
    return {
        "prediction": plan,
        "schema_valid": not errors,
        "errors": errors,
        "intent_correct": p.get("intent") == target["intent"],
        "action_correct": p.get("proposed_action") == target["proposed_action"],
        "slots_exact": canonical_json(p.get("candidate_slots")) == canonical_json(target["candidate_slots"]),
        "facts_exact": isinstance(p.get("required_fact_refs"), list)
        and all(isinstance(ref, str) for ref in p["required_fact_refs"])
        and set(p["required_fact_refs"]) == set(target["required_fact_refs"]),
        "tool_exact": "tool_request" in p and canonical_json(p["tool_request"]) == canonical_json(target["tool_request"]),
        "clarification_correct": p.get("needs_clarification") is target["needs_clarification"],
        "action_allowed": p.get("proposed_action") in allowed,
        "target_intent": target["intent"],
        "predicted_intent": p.get("intent") if isinstance(p.get("intent"), str) else "invalid",
    }


def _class_f1_stats(scores: list[dict[str, Any]], label: str, denom: int) -> dict[str, Any]:
    tp = sum(s["target_intent"] == label and s["predicted_intent"] == label for s in scores)
    fp = sum(s["target_intent"] != label and s["predicted_intent"] == label for s in scores)
    fn = sum(s["target_intent"] == label and s["predicted_intent"] != label for s in scores)
    support = sum(s["target_intent"] == label for s in scores)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / support if support else 0.0
    f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0
    return {"support": support, "precision": precision, "recall": recall, "f1": f1, "rate_over_expected": tp / denom}


def summarize(
    scores: list[dict[str, Any]],
    *,
    expected_count: int | None = None,
    expected_labels: list[str] | None = None,
    taxonomy: list[str] | None = None,
) -> dict[str, Any]:
    if not scores and not expected_labels:
        raise ValueError("cannot_score_zero_predictions")
    count = len(scores)
    denom = expected_count if expected_count is not None and expected_count >= count else count
    if expected_labels is not None:
        denom = len(expected_labels)
        missing = Counter(expected_labels)
        missing.subtract(s["target_intent"] for s in scores)
        if any(n < 0 for n in missing.values()):
            raise ValueError("unexpected_target_label")
    else:
        missing = Counter()
    classified = scores + [{"target_intent": label, "predicted_intent": "<missing>"}
                           for label in missing.elements()]
    missing_or_failed = max(0, denom - count)

    primary_metrics = {key + "_rate": sum(bool(s[key]) for s in scores) / denom for key in METRIC_KEYS}
    conditional_metrics = {key + "_rate": sum(bool(s[key]) for s in scores) / count for key in METRIC_KEYS} if count else {}

    target_labels = sorted({s["target_intent"] for s in classified})
    declared_labels = sorted(set(taxonomy)) if taxonomy else target_labels
    observed_union = sorted({s["target_intent"] for s in scores} | {s["predicted_intent"] for s in scores})
    unsupported_predicted = sorted(set(observed_union) - set(declared_labels))

    per_class = {label: _class_f1_stats(classified, label, denom) for label in declared_labels}
    supported_f1s = [stats["f1"] for stats in per_class.values() if stats["support"] > 0]
    macro_f1_declared = (sum(supported_f1s) / len(supported_f1s)) if supported_f1s else 0.0
    if denom > count and expected_labels is None:
        macro_f1_declared = None  # Cannot infer which classes failed.

    union_f1s = [_class_f1_stats(scores, label, count)["f1"] for label in observed_union]
    macro_f1_union = sum(union_f1s) / len(union_f1s) if union_f1s else None

    timings = sorted(s["latency_ms"] for s in scores)
    return {
        "examples": count,
        "expected_examples": denom,
        "coverage": count / denom,
        "missing_or_failed": missing_or_failed,
        **primary_metrics,
        "conditional_on_return": conditional_metrics,
        "intent_macro_f1": macro_f1_declared,
        "intent_macro_f1_observed_union": macro_f1_union,
        "confusion_matrix": {label: dict(Counter(s["predicted_intent"] for s in classified
                                                   if s["target_intent"] == label)) for label in target_labels},
        "per_class_support": per_class,
        "unsupported_predicted_labels": unsupported_predicted,
        "latency_p50_ms": timings[max(0, math.ceil(count * 0.5) - 1)] if count else None,
        "latency_p95_ms": timings[max(0, math.ceil(count * 0.95) - 1)] if count else None,
        "schema_error_counts": dict(Counter(e for s in scores for e in s["errors"])),
    }

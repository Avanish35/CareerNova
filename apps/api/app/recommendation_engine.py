"""Deterministic, content-based career matching with inspectable evidence."""
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import fsum, isfinite

from .assessment_scoring import DIMENSIONS
from .riasec_scoring import DIMENSIONS as RIASEC

ALGORITHM_VERSION = "career-compatibility-v1"
WEIGHTS_VERSION = "prototype-weights-v1"
SUPPORTED_FEATURE_VERSION = "student-features-v1"
DEFAULT_WEIGHTS = {
    "riasec": 0.30, "personality": 0.10, "aptitude": 0.30,
    "emotional_intelligence": 0.10, "academics": 0.20,
}
FEATURE_KEYS = {"riasec": RIASEC.keys(), **{group: set(keys) for group, keys in DIMENSIONS.items()}}
SIMILARITY_GROUPS = {"riasec", "personality"}
SUBJECT_ALIASES = {
    "math": "mathematics", "maths": "mathematics",
    "computer": "computer science", "computing": "computer science",
    "social studies": "social science", "social sciences": "social science",
}


@dataclass(frozen=True)
class Candidate:
    key: str
    title: str
    description: str
    targets: Mapping[str, Mapping[str, float]]


def unit_value(value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise ValueError("Features and targets must be finite numbers between 0 and 1")
    return float(value)


def normalize_features(features: Mapping[str, Mapping[str, float] | None]) -> dict[str, dict[str, float]]:
    if set(features) - DEFAULT_WEIGHTS.keys():
        raise ValueError("Unknown feature group")
    normalized = {}
    for group, values in features.items():
        bucket: dict[str, list[float]] = defaultdict(list)
        for key, value in (values or {}).items():
            name = " ".join(key.strip().split())
            if group == "academics":
                name = SUBJECT_ALIASES.get(name.casefold(), name.casefold())
            elif group == "riasec":
                name = name.upper()
            else:
                name = name.casefold()
            if not name or (group in FEATURE_KEYS and name not in FEATURE_KEYS[group]):
                raise ValueError(f"Unknown feature key for {group}")
            bucket[name].append(unit_value(value))
        if bucket:
            normalized[group] = {key: round(fsum(bucket[key]) / len(bucket[key]), 6) for key in sorted(bucket)}
    return normalized


def resolve_weights(overrides: Mapping[str, float] | None = None) -> dict[str, float]:
    merged = {**DEFAULT_WEIGHTS, **(overrides or {})}
    if merged.keys() != DEFAULT_WEIGHTS.keys():
        raise ValueError("Unknown recommendation weight")
    if any(isinstance(value, bool) or not isinstance(value, (float, int))
           or not 0 <= value <= 1 or not isfinite(value) for value in merged.values()):
        raise ValueError("Weights must be finite numbers between 0 and 1")
    total = fsum(merged.values())
    if not total:
        raise ValueError("At least one weight must be positive")
    return {group: merged[group] / total for group in DEFAULT_WEIGHTS}


def explain_candidate(
    candidate: Candidate, features: Mapping[str, Mapping[str, float]], weights: Mapping[str, float],
) -> dict | None:
    targets = normalize_features(candidate.targets)
    dimensions = {}
    for group, weight in weights.items():
        if weight == 0:
            continue
        expected = targets.get(group, {})
        observed = features.get(group, {})
        missing = sorted(expected.keys() - observed.keys())
        comparisons = {}
        method = "preference_similarity" if group in SIMILARITY_GROUPS else "target_attainment"
        for key in sorted(expected.keys() & observed.keys()):
            target, value = expected[key], observed[key]
            if method == "preference_similarity":
                match = 1 - abs(value - target)
            else:
                match = min(value / target, 1) if target else 1
            comparisons[key] = {"student": value, "target": target, "compatibility": match}
        coverage = len(comparisons) / len(expected) if expected else 0
        score = fsum(item["compatibility"] for item in comparisons.values()) / len(comparisons) if comparisons else None
        dimensions[group] = {
            "method": method, "score": score, "coverage": coverage, "configured_weight": weight,
            "effective_weight": weight * coverage, "contribution": None,
            "missing_features": missing, "features": comparisons,
        }

    coverage = fsum(item["effective_weight"] for item in dimensions.values())
    if not coverage:
        return None
    for item in dimensions.values():
        item["effective_weight"] /= coverage
        if item["score"] is not None:
            item["contribution"] = item["score"] * item["effective_weight"]
    score = fsum(item["contribution"] for item in dimensions.values() if item["contribution"] is not None)
    return {
        "career_id": candidate.key, "title": candidate.title, "description": candidate.description,
        "compatibility": round(score, 6), "coverage": round(coverage, 6),
        "missing_dimensions": [group for group, item in dimensions.items() if item["score"] is None],
        "dimensions": dimensions,
    }


def rank_careers(
    candidates: Sequence[Candidate], features: Mapping[str, Mapping[str, float]], weights: Mapping[str, float],
    top_k: int,
) -> list[dict]:
    """Rank canonical inputs using weights returned by resolve_weights."""
    if type(top_k) is not int or top_k < 1:
        raise ValueError("Top-K must be a positive integer")
    if len({candidate.key for candidate in candidates}) != len(candidates):
        raise ValueError("Career identifiers must be unique")
    results = [result for candidate in candidates if (result := explain_candidate(candidate, features, weights))]
    results.sort(key=lambda item: (-item["compatibility"], -item["coverage"], item["career_id"]))
    return [dict(item, rank=index) for index, item in enumerate(results[:top_k], 1)]

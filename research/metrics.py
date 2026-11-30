"""Offline metrics. An undefined denominator is represented by None."""
from collections import Counter
from math import log2
from random import Random
from statistics import mean


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def ranking_metrics(ranking, grades, cutoffs, threshold):
    relevant = {career for career, grade in grades.items() if grade >= threshold}
    reciprocal = next((1 / i for i, item in enumerate(ranking, 1) if item in relevant), 0.0)
    metrics = {"mrr": reciprocal if relevant else None}
    ideal_grades = sorted(grades.values(), reverse=True)

    def dcg(values):
        return sum((2 ** grade - 1) / log2(i + 2) for i, grade in enumerate(values))

    for k in cutoffs:
        hits = len(set(ranking[:k]) & relevant)
        metrics[f"precision@{k}"] = hits / k
        metrics[f"recall@{k}"] = ratio(hits, len(relevant))
        metrics[f"ndcg@{k}"] = ratio(dcg([grades[item] for item in ranking[:k]]), dcg(ideal_grades[:k]))
    return metrics


def agreement(pairs, scale_max):
    """Quadratic-weighted Cohen's kappa and exact agreement for one rater pair."""
    if not pairs:
        return {"n": 0, "exact_agreement": None, "quadratic_kappa": None}
    left, right = map(Counter, zip(*pairs))
    n = len(pairs)
    observed = sum((a - b) ** 2 for a, b in pairs) / n
    expected = sum((a - b) ** 2 * x * y for a, x in left.items() for b, y in right.items()) / n ** 2
    if any(not 0 <= value <= scale_max for pair in pairs for value in pair):
        raise ValueError("Rating is outside the agreement scale")
    return {"n": n, "exact_agreement": sum(a == b for a, b in pairs) / n,
            "quadratic_kappa": 1 - observed / expected if expected else None}


def paired_difference(left, right, seed, replicates, *, synthetic):
    """Compare case-level scores using shared case IDs and a percentile bootstrap."""
    deltas = [right[key] - left[key] for key in sorted(left.keys() & right.keys())
              if left[key] is not None and right[key] is not None]
    result = {"n": len(deltas), "mean_delta": mean(deltas) if deltas else None,
              "ci_low": None, "ci_high": None}
    if len(deltas) < 2 or synthetic or not replicates:
        return result
    rng = Random(seed)
    draws = sorted(mean(rng.choices(deltas, k=len(deltas))) for _ in range(replicates))
    last = len(draws) - 1
    return dict(result, ci_low=draws[int(last * .025)], ci_high=draws[int(last * .975)])

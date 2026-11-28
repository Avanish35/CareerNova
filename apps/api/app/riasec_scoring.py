from collections import defaultdict
from collections.abc import Mapping
from uuid import UUID

DIMENSIONS = {
    "R": "Realistic", "I": "Investigative", "A": "Artistic",
    "S": "Social", "E": "Enterprising", "C": "Conventional",
}
SCORING_VERSION = "riasec-linear-v1"


def score_riasec(dimensions: Mapping[UUID, str], ratings: Mapping[UUID, int]) -> dict:
    if dimensions.keys() != ratings.keys():
        raise ValueError("Every question must have a rating")
    if set(dimensions.values()) != DIMENSIONS.keys():
        raise ValueError("The instrument must cover all six dimensions")

    grouped = defaultdict(list)
    for question, dimension in dimensions.items():
        rating = ratings[question]
        if type(rating) is not int or not 1 <= rating <= 5:
            raise ValueError("Ratings must be integers from 1 to 5")
        grouped[dimension].append(rating)

    return {
        code: {
            "raw": sum(grouped[code]),
            "count": len(grouped[code]),
            "normalized": round(25 * (sum(grouped[code]) - len(grouped[code])) / len(grouped[code]), 2),
        }
        for code in DIMENSIONS
    }

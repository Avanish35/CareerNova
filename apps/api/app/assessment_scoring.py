from decimal import Decimal

DIMENSIONS = {
    "personality": ("extraversion", "intuition", "thinking", "judging"),
    "aptitude": ("numerical", "logical", "verbal", "spatial"),
    "emotional_intelligence": ("self_awareness", "self_regulation", "empathy", "social_skills", "emotional_understanding"),
}
SCORING_VERSION = "assessment-v1"


def score_assessment(kind: str, questions: list[dict], answers: dict[str, int]) -> dict:
    results = {}
    for dimension in DIMENSIONS[kind]:
        items = [item for item in questions if item["dimension"] == dimension]
        if not items:
            raise ValueError(f"Missing instrument dimension: {dimension}")
        if kind == "aptitude":
            raw = sum(answers.get(item["id"]) == item["correct"] for item in items)
            minimum, maximum = 0, len(items)
        else:
            raw = sum(6 - answers[item["id"]] if item.get("reverse") else answers[item["id"]] for item in items)
            minimum, maximum = len(items), 5 * len(items)
        results[dimension] = {
            "raw": raw, "minimum": minimum, "maximum": maximum,
            "normalized": round((raw - minimum) / (maximum - minimum), 6),
        }
    return results


def academic_ratio(marks: Decimal, maximum: Decimal) -> float:
    if maximum <= 0 or marks < 0 or marks > maximum:
        raise ValueError("Invalid academic marks")
    return round(float(marks / maximum), 6)

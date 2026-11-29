import json
import re
from math import fsum

from ...recommendation_engine import FEATURE_KEYS
from ...recommendation_routes import RankedCareer
from .provider import InvalidModelOutput, OpenAIProvider
from .schemas import (
    ActionChoice, CareerChoices, CareerExplanation, Citation, Evidence, MatchFactor,
    ModelChoices, ProfileObservation, RoadmapStep,
)

EDUCATION_TOPICS = {
    "stream": re.compile(r"\b(streams?|commerce|humanities|subject combination)\b", re.I),
    "degree": re.compile(r"\b(degrees?|diplomas?|bachelor(?:s)?|undergraduate|b\.?tech|b\.?sc|mbbs)\b", re.I),
    "entrance_exam": re.compile(r"\b(entrance|admission test|jee|neet|cuet|clat|nata|uceed|nift|cet)\b", re.I),
}
ACTION_TOPICS = {"review_stream": "stream", "review_degree": "degree", "verify_exam": "entrance_exam"}
STAGE_ORDER = {"now": 0, "this_term": 1, "before_applying": 2}
DIMENSION_NAMES = {
    "riasec": "career interests", "personality": "personality preferences",
    "aptitude": "reasoning practice", "emotional_intelligence": "emotional skills",
    "academics": "subject performance",
}


def evidence_context(
    ranked: list[RankedCareer], evidence: dict[str, list[Evidence]], features: dict, school_class: int | None,
) -> str:
    # The saved vector has no user IDs. Project only known feature names and
    # aggregate academics so free-text subjects, board and raw marks stay local.
    profile = {group: {key: value for key, value in features.get(group, {}).items() if key in allowed}
               for group, allowed in FEATURE_KEYS.items()}
    marks = list(features.get("academics", {}).values())
    profile["academics"] = {"mean_normalized": round(fsum(marks) / len(marks), 3), "subject_count": len(marks)} if marks else {}
    return json.dumps({
        "education_context": "India, school Classes 9–12",
        "school_class": school_class,
        "student_profile": profile,
        "careers": [
            {"career_id": item.career_id, "title": item.title, "rank": item.rank,
             "compatibility": item.compatibility, "coverage": item.coverage,
             "missing_dimensions": item.missing_dimensions,
             "dimensions": {key: {"score": row.score, "coverage": row.coverage,
                                  "contribution": row.contribution} for key, row in item.dimensions.items()},
             "sources": [{"citation_id": source.citation_id, "title": source.title, "text": source.text}
                         for source in evidence[item.career_id]]}
            for item in ranked if evidence[item.career_id]
        ],
    }, ensure_ascii=False)


def validated_selection(output: ModelChoices, evidence: dict[str, list[Evidence]]) -> dict[str, CareerChoices | None]:
    scope = {career for career, sources in evidence.items() if sources}
    if any(item.career_id not in scope for item in output.careers):
        return dict.fromkeys(scope)
    result = {}
    for item in output.careers:
        allowed = {source.citation_id: source for source in evidence[item.career_id]}
        selected = {choice.citation_id: choice.topic for choice in item.citations}
        steps = {step.stage for step in item.roadmap}
        if (item.career_id in result or len(selected) != len(item.citations) or len(selected) > 4
                or len(steps) != len(item.roadmap) or len({step.action for step in item.roadmap}) != len(item.roadmap)
                or any(key not in allowed or (topic in EDUCATION_TOPICS and not EDUCATION_TOPICS[topic].search(allowed[key].text))
                       for key, topic in selected.items())
                or any(not valid_action(step, selected) for step in item.roadmap)):
            result[item.career_id] = None
        else:
            result[item.career_id] = item
    return result


def valid_action(step: ActionChoice, selected: dict) -> bool:
    required = ACTION_TOPICS.get(step.action)
    if required is None:
        return step.citation_id is None
    return selected.get(step.citation_id) == required


def profile_observations(item: RankedCareer) -> tuple[list[ProfileObservation], list[ProfileObservation]]:
    strengths, gaps = [], []
    for group in ("aptitude", "emotional_intelligence", "academics"):
        dimension = item.dimensions.get(group)
        if not dimension:
            continue
        for feature, row in sorted(dimension.features.items()):
            observation = ProfileObservation(
                dimension=group, feature=feature, student_value=row.student, demonstration_target=row.target,
            )
            (strengths if row.student >= row.target else gaps).append(observation)
    strengths.sort(key=lambda row: -(row.student_value - row.demonstration_target))
    gaps.sort(key=lambda row: -(row.demonstration_target - row.student_value))
    return strengths[:3], gaps[:3]


def make_step(step: ActionChoice, school_class: int | None, practice: str) -> RoadmapStep:
    descriptions = {
        "practice": practice,
        "reflect": "Write down what you enjoyed or found difficult, then discuss it with a teacher or counsellor.",
        "review_stream": (
            "Compare the subject choices in this source with the streams your school offers."
            if school_class in (9, 10) else
            "Ask a counsellor how your current or planned subjects relate to the options in this source."
        ),
        "review_degree": "List options described in the source and check current programme prerequisites with the institution.",
        "verify_exam": "Check the official exam authority for current eligibility, dates and application steps before applying.",
    }
    return RoadmapStep(**step.model_dump(), description=descriptions[step.action])


def build_explanations(
    ranked: list[RankedCareer], evidence: dict[str, list[Evidence]], provider: OpenAIProvider,
    features: dict, school_class: int | None,
) -> tuple[list[CareerExplanation], str | None]:
    selection = {}
    model = None
    if any(evidence.values()):
        model = provider.model
        try:
            selection = validated_selection(provider.choose(evidence_context(ranked, evidence, features, school_class)), evidence)
        except InvalidModelOutput:
            pass

    explanations = []
    for item in ranked:
        chosen = selection.get(item.career_id)
        sources = {source.citation_id: source for source in evidence[item.career_id]}
        citations = [Citation(**choice.model_dump(), evidence=sources[choice.citation_id])
                     for choice in chosen.citations] if chosen else []
        if citations:
            status = "grounded"
        elif sources and chosen is None:
            status = "review_required"
        else:
            status = "insufficient_evidence"
        factors = [
            MatchFactor(dimension=dimension, compatibility=row.score, contribution=row.contribution)
            for dimension, row in sorted(item.dimensions.items())
            if row.score is not None and row.contribution is not None
        ]
        factors.sort(key=lambda factor: -factor.contribution)
        strengths, gaps = profile_observations(item)
        practice = (
            f"Try a short practice activity in {gaps[0].feature.replace('_', ' ')} and note what you learned."
            if gaps else "Try one short activity related to this career and reflect on which parts interest you."
        )
        actions = chosen.roadmap if chosen and citations else []
        if not actions:
            actions = [ActionChoice(stage="now", action="practice", citation_id=None),
                       ActionChoice(stage="this_term", action="reflect", citation_id=None)]
        topics = {citation.topic for citation in citations}
        uncertainties = [f"Source evidence for {text} is unavailable in this report."
                         for key, text in (("stream", "school streams"), ("degree", "degrees"),
                                           ("entrance_exam", "entrance examinations")) if key not in topics]
        if item.missing_dimensions:
            uncertainties.append("Some profile dimensions have no evidence for this match.")
        if status == "review_required":
            uncertainties.append("The model response could not be grounded in the retrieved sources.")
        suitability = (
            f"The largest contribution to this demonstration match came from {DIMENSION_NAMES[factors[0].dimension]}. "
            if factors else "This match has limited scoring detail. "
        ) + f"Available profile evidence covered {item.coverage:.0%} of the weighted career targets."
        explanations.append(CareerExplanation(
            career_id=item.career_id, title=item.title, rank=item.rank, compatibility=item.compatibility,
            coverage=item.coverage, missing_dimensions=item.missing_dimensions, match_factors=factors,
            status=status, citations=citations, school_class=school_class, suitability=suitability,
            strengths=strengths, skill_gaps=gaps, uncertainties=uncertainties,
            roadmap=[make_step(step, school_class, practice) for step in sorted(actions, key=lambda step: STAGE_ORDER[step.stage])],
        ))
    return explanations, model

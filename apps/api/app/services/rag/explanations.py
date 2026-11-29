import json

from ...recommendation_routes import RankedCareer
from .provider import InvalidModelOutput, OpenAIProvider
from .schemas import CareerExplanation, Citation, Evidence, MatchFactor, ModelChoices


def evidence_context(ranked: list[RankedCareer], evidence: dict[str, list[Evidence]]) -> str:
    # No account IDs, student scores, marks, or user-entered fields go to OpenAI.
    return json.dumps([
        {"career_id": item.career_id, "title": item.title, "sources": [
            {"citation_id": source.citation_id, "title": source.title, "text": source.text}
            for source in evidence[item.career_id]
        ]}
        for item in ranked if evidence[item.career_id]
    ], ensure_ascii=False)


def validated_selection(output: ModelChoices, evidence: dict[str, list[Evidence]]) -> dict[str, list[Citation] | None]:
    scope = {career for career, sources in evidence.items() if sources}
    if any(item.career_id not in scope for item in output.careers):
        return dict.fromkeys(scope)
    selection: dict[str, list[Citation] | None] = {}
    for item in output.careers:
        allowed = {source.citation_id: source for source in evidence[item.career_id]}
        ids = [choice.citation_id for choice in item.citations]
        if (item.career_id in selection or len(ids) > 3 or len(set(ids)) != len(ids)
                or any(citation_id not in allowed for citation_id in ids)):
            selection[item.career_id] = None
        else:
            selection[item.career_id] = [
                Citation(**choice.model_dump(), evidence=allowed[choice.citation_id]) for choice in item.citations
            ]
    return selection


def build_explanations(
    ranked: list[RankedCareer], evidence: dict[str, list[Evidence]], provider: OpenAIProvider,
) -> tuple[list[CareerExplanation], str | None]:
    selection = {}
    model = None
    if any(evidence.values()):
        model = provider.model
        try:
            selection = validated_selection(provider.choose(evidence_context(ranked, evidence)), evidence)
        except InvalidModelOutput:
            pass

    explanations = []
    for item in ranked:
        citations = selection.get(item.career_id)
        if citations:
            status = "grounded"
        elif evidence[item.career_id] and citations is None:
            status = "review_required"
        else:
            status = "insufficient_evidence"
        factors = [
            MatchFactor(dimension=dimension, compatibility=row.score, contribution=row.contribution)
            for dimension, row in sorted(item.dimensions.items(), key=lambda pair: pair[0])
            if row.score is not None and row.contribution is not None
        ]
        factors.sort(key=lambda factor: -factor.contribution)
        explanations.append(CareerExplanation(
            career_id=item.career_id, title=item.title, rank=item.rank, compatibility=item.compatibility,
            coverage=item.coverage, missing_dimensions=item.missing_dimensions, match_factors=factors,
            status=status, citations=citations or [],
        ))
    return explanations, model

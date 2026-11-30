import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
import httpx
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import rag_routes
from app.models import User
from app.services.rag.documents import chunk_text, clean_text
from app.services.rag.explanations import validated_selection
from app.services.rag.models import CareerDocument, DocumentChunk, EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, ExplanationReport
from app.services.rag.provider import GeminiProvider, InvalidModelOutput, OpenAIProvider, ProviderUnavailable
from app.services.rag.schemas import CareerExplanation, Evidence, ModelChoices
from test_riasec import permit

VECTOR = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)
ADMIN = "/api/v1/admin/rag"
RUNS = "/api/v1/recommendations/runs"


def test_gemini_embeddings_and_structured_citations(monkeypatch):
    provider = GeminiProvider("fixture-key", "fixture-model")
    calls = []
    choices = {"careers": [{"career_id": "fixture", "citations": [{"citation_id": "E1-1", "topic": "skills"}], "roadmap": []}]}

    def post(url, *, headers, timeout, **kwargs):
        payload = kwargs["json"]
        calls.append((url, payload))
        assert "fixture-key" not in url and headers["x-goog-api-key"] == "fixture-key"
        if url.endswith("batchEmbedContents"):
            data = {"embeddings": [{"values": VECTOR} for _ in payload["requests"]]}
        else:
            data = {"candidates": [{"finishReason": "STOP", "content": {"parts": [
                {"text": "thought", "thought": True}, {"text": json.dumps(choices)},
            ]}}]}
        return httpx.Response(200, json=data, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    assert provider.embed(["document"]) == [VECTOR]
    assert provider.embed(["query"], query=True) == [VECTOR]
    assert provider.choose("{}").model_dump() == choices
    assert calls[0][1]["requests"][0]["taskType"] == "RETRIEVAL_DOCUMENT"
    assert calls[1][1]["requests"][0]["taskType"] == "RETRIEVAL_QUERY"
    assert calls[2][1]["generationConfig"]["responseMimeType"] == "application/json"
    monkeypatch.setattr(provider, "post", lambda *args: {"candidates": []})
    with pytest.raises(InvalidModelOutput):
        provider.choose("{}")
    monkeypatch.setattr(provider, "post", lambda *args: {"embeddings": [{"values": [0]}]})
    with pytest.raises(ProviderUnavailable):
        provider.embed(["bad shape"])


def test_chunking_preserves_source_and_bounds():
    raw = "  Career   text\r\n\r\n\x00" + " ".join(f"word{n:02}" for n in range(40))
    cleaned = clean_text(raw)
    assert cleaned.startswith("Career text\n\nword00")
    chunks = chunk_text(cleaned, size=75, overlap=18)
    assert len(chunks) > 1 and all(len(chunk) <= 75 and chunk in cleaned for chunk in chunks)
    assert chunks[0].split()[-1] in chunks[1].split()
    assert "".join(chunk_text("x" * 151, size=75, overlap=0)) == "x" * 151
    with pytest.raises(ValueError):
        chunk_text("")
    with pytest.raises(ValueError):
        chunk_text("text", size=20, overlap=10)


def test_openai_adapter_uses_validated_structured_output_and_vectors():
    provider = OpenAIProvider("synthetic", "example-model")
    provider.client = Mock()
    provider.client.embeddings.create.return_value.data = [
        SimpleNamespace(index=1, embedding=VECTOR), SimpleNamespace(index=0, embedding=VECTOR),
    ]
    assert provider.embed(["a", "b"]) == [VECTOR, VECTOR]
    assert provider.client.embeddings.create.call_args.kwargs["dimensions"] == EMBEDDING_DIMENSIONS
    provider.client.embeddings.create.return_value.data = [SimpleNamespace(index=0, embedding=[1.0])]
    with pytest.raises(ProviderUnavailable):
        provider.embed(["a"])
    provider.client.responses.parse.return_value.output_parsed = ModelChoices(careers=[])
    assert provider.choose("{}").careers == []
    assert not provider.client.responses.parse.call_args.kwargs["store"]
    provider.client.responses.parse.return_value.output_parsed = None
    with pytest.raises(InvalidModelOutput):
        provider.choose("{}")
    with pytest.raises(ValidationError):
        ModelChoices.model_validate({"careers": [{"career_id": "x", "rank": 1, "citations": [], "roadmap": []}]})


def test_roadmap_rejects_wrong_education_topic_and_unselected_sources():
    evidence = Evidence(
        citation_id="E1-1", document_id=uuid4(), chunk_id=uuid4(), title="Source", publisher="Publisher",
        source_url="https://example.org", revision=1, published_on=None, verified_on="2025-01-01",
        content_hash="hash", position=1, similarity=1, text="This source describes a degree in design.",
    )
    for topic, step in [
        ("entrance_exam", []),
        ("degree", [{"stage": "now", "action": "review_degree", "citation_id": "E2-1"}]),
        ("degree", [{"stage": "now", "action": "verify_exam", "citation_id": "E1-1"}]),
    ]:
        output = ModelChoices.model_validate({"careers": [{
            "career_id": "design", "citations": [{"citation_id": "E1-1", "topic": topic}], "roadmap": step,
        }]})
        assert validated_selection(output, {"design": [evidence]}) == {"design": None}


def test_previous_report_has_safe_defaults_for_new_fields():
    result = CareerExplanation.model_validate({
        "career_id": "design", "title": "Design", "rank": 1, "compatibility": 0.8,
        "coverage": 0.4, "missing_dimensions": [], "match_factors": [],
        "status": "insufficient_evidence", "citations": [],
    })
    assert result.suitability is None
    assert result.roadmap == result.strengths == result.skill_gaps == result.uncertainties == []


def test_ingestion_explanation_and_permissions(app_client, monkeypatch):
    client, engine, headers = app_client
    user, other, admin = uuid4(), uuid4(), uuid4()
    with Session(engine) as database:
        database.add(User(id=admin, role="administrator"))
        database.commit()
    permit(client, headers, user, admin)
    permit(client, headers, other, admin)
    owner, administrator = headers(user), headers(admin)

    fake = Mock(model="mock-explanation-model", embedding_model=EMBEDDING_MODEL)
    orthogonal = [0.0, 1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 2)
    fake.embed.side_effect = lambda texts, **kwargs: [orthogonal if "Off-topic" in text else VECTOR for text in texts]
    client.app.dependency_overrides[rag_routes.get_provider] = lambda: fake

    def get_evidence(database, profile_id, vector, rank, minimum, embedding_model):
        doc = database.scalar(select(CareerDocument).where(CareerDocument.career_profile_id == profile_id)
                              .order_by(CareerDocument.revision.desc()).limit(1))
        chunk = database.scalar(select(DocumentChunk).where(DocumentChunk.document_id == doc.id))
        return [Evidence(citation_id=f"E{rank}-1", document_id=doc.id, chunk_id=chunk.id,
                         title=doc.title, publisher=doc.publisher, source_url=doc.source_url, revision=doc.revision,
                         published_on=doc.published_on, verified_on=doc.verified_on, content_hash=doc.content_hash,
                         similarity=1, text=chunk.text, position=chunk.position)]

    if engine.dialect.name != "postgresql":
        monkeypatch.setattr(rag_routes, "retrieve_evidence", get_evidence)

    assert client.get(ADMIN + "/careers", headers=owner).status_code == 403
    assert client.patch("/api/v1/academics", headers=owner, json={"grade": 10, "board": "Private synthetic board"}).status_code == 200
    assert client.post("/api/v1/academics", headers=owner, json={
        "subject": "mathematics", "marks": 81, "maximum_marks": 100,
    }).status_code == 201
    run = client.post(RUNS, headers=owner, json={"top_k": 2}).json()
    endpoint = f"{RUNS}/{run['id']}/reports"
    assert client.post(endpoint, headers=headers(other)).status_code == 404
    no_source = client.post(endpoint, headers=owner)
    assert no_source.status_code == 201, no_source.text
    assert {career["status"] for career in no_source.json()["careers"]} == {"insufficient_evidence"}
    fake.embed.assert_not_called()
    fake.choose.assert_not_called()

    targets = {row["key"]: row["id"] for row in client.get(ADMIN + "/careers", headers=administrator).json()}
    first, second = (item["career_id"] for item in run["results"])
    excluded = next(key for key in targets if key not in {first, second})

    def ingest(career_id, text, revision=1, url="https://example.org/career"):
        return client.post(ADMIN + "/documents", headers=administrator, json={
            "career_profile_id": targets[career_id], "title": "Synthetic practice source",
            "publisher": "Synthetic publisher", "source_url": url,
            "published_on": "2025-01-01", "verified_on": "2025-01-02", "revision": revision, "text": text,
        })

    initial = ingest(first, "An old excerpt.")
    assert initial.status_code == 200
    assert ingest(first, "An old excerpt.").json() == initial.json()
    assert fake.embed.call_count == 1
    assert ingest(first, "Trying to change a revision.").status_code == 409
    new_doc = ingest(first, "The current excerpt describes a degree and a practice project.", revision=2).json()
    assert ingest(second, "A separate career has a different practice project.").status_code == 200
    assert ingest(excluded, "This text is outside the requested careers.").status_code == 200
    assert ingest(first, "Off-topic chapter.", url="https://example.org/irrelevant").status_code == 200

    def choose(context):
        assert all(private not in context for private in (
            str(user), str(run["id"]), "Private synthetic board", "An old excerpt.", "outside the requested careers",
            "Off-topic",
        ))
        payload = json.loads(context)
        assert payload["school_class"] == 10
        assert payload["student_profile"]["academics"] == {"mean_normalized": 0.81, "subject_count": 1}
        assert set(payload["student_profile"]) == {"riasec", "personality", "aptitude", "emotional_intelligence", "academics"}
        data = payload["careers"]
        assert [row["career_id"] for row in data] == [first, second]
        assert data[0]["rank"] == 1 and "academics" in data[0]["dimensions"]
        citation = data[0]["sources"][0]["citation_id"]
        return ModelChoices.model_validate({"careers": [
            {"career_id": second, "citations": [{"citation_id": citation, "topic": "education"}], "roadmap": []},
            {"career_id": first, "citations": [{"citation_id": citation, "topic": "degree"}], "roadmap": [
                {"stage": "before_applying", "action": "review_degree", "citation_id": citation},
                {"stage": "now", "action": "practice", "citation_id": None},
            ]},
        ]})

    fake.choose.side_effect = choose
    created = client.post(endpoint, headers=owner)
    assert created.status_code == 201, created.text
    report = created.json()
    assert [(row["career_id"], row["rank"], row["compatibility"], row["coverage"]) for row in report["careers"]] == [
        (row["career_id"], row["rank"], row["compatibility"], row["coverage"]) for row in run["results"]
    ]
    good, bad = report["careers"]
    assert good["status"] == "grounded" and good["match_factors"]
    assert good["suitability"] and good["strengths"]
    assert good["school_class"] == 10
    assert [step["stage"] for step in good["roadmap"]] == ["now", "before_applying"]
    assert good["roadmap"][1]["citation_id"] == good["citations"][0]["citation_id"]
    assert any("entrance examinations" in value for value in good["uncertainties"])
    assert good["citations"][0]["evidence"]["document_id"] == new_doc["id"]
    assert bad["status"] == "review_required" and bad["citations"] == []
    assert bad["roadmap"][0]["citation_id"] is None
    assert client.get(f"{endpoint}/{report['id']}", headers=owner).json() == report
    assert client.get(endpoint, headers=owner).json()[0]["id"] == report["id"]
    assert client.get(endpoint, headers=headers(other)).status_code == 404
    assert client.get(f"{endpoint}/{report['id']}", headers=headers(other)).status_code == 404
    assert client.get(f"{RUNS}/{run['id']}", headers=owner).json() == run
    fake.choose.side_effect = ProviderUnavailable
    assert client.post(endpoint, headers=owner).status_code == 503
    with Session(engine) as database:
        assert database.scalar(select(func.count()).select_from(ExplanationReport)) == 2

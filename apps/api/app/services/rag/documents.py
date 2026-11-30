from hashlib import sha256
import re
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from ...recommendation_models import CareerProfile
from .models import CareerDocument, DocumentChunk, EMBEDDING_MODEL
from .provider import RagProvider, validate_vectors
from .schemas import DocumentInput, Evidence, IngestedDocument

CHUNKER_VERSION = "bounded-text-v1"
EVIDENCE_LIMIT = 4


class DocumentConflict(Exception):
    pass


def clean_text(text: str) -> str:
    lines = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text).splitlines()
    return re.sub(r"\n{3,}", "\n\n", "\n".join(" ".join(line.split()) for line in lines)).strip()


def chunk_text(text: str, size: int = 1400, overlap: int = 180) -> list[str]:
    if not 0 <= overlap < size // 2:
        raise ValueError("Chunk overlap must be less than half the size")
    if not text:
        raise ValueError("Document has no usable text")
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            boundary = max(text.rfind(" ", start + size // 2, end), text.rfind("\n", start + size // 2, end))
            if boundary >= 0:
                end = boundary
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == len(text):
            break
        start = end - overlap
        # Keep whole words when possible. Long unbroken strings still have a hard size bound.
        if start and not text[start - 1].isspace():
            spaces = [position for marker in (" ", "\n") if (position := text.find(marker, start, end)) >= 0]
            if spaces:
                start = min(spaces) + 1
    return chunks


def ingest_document(database: Session, payload: DocumentInput, provider: RagProvider) -> IngestedDocument:
    if payload.verified_on > date.today() or (payload.published_on and payload.published_on > payload.verified_on):
        raise ValueError("Verification must be on or after publication and cannot be in the future")
    source = clean_text(payload.text)
    chunks = chunk_text(source)
    content_hash = sha256(source.encode("utf-8")).hexdigest()
    url = str(payload.source_url)
    identity = select(CareerDocument).where(
        CareerDocument.career_profile_id == payload.career_profile_id,
        CareerDocument.source_url == url, CareerDocument.revision == payload.revision,
    )

    def existing_result(document: CareerDocument) -> IngestedDocument:
        if document.embedding_model != provider.embedding_model:
            raise DocumentConflict("This revision uses another embedding model. Ingest it with a new revision number.")
        if (document.content_hash, document.title, document.publisher, document.published_on, document.verified_on) != (
            content_hash, payload.title, payload.publisher, payload.published_on, payload.verified_on,
        ):
            raise DocumentConflict("This revision already exists. Use a new revision for changed text or metadata.")
        count = database.scalar(select(func.count()).select_from(DocumentChunk)
                                .where(DocumentChunk.document_id == document.id))
        return IngestedDocument(id=document.id, content_hash=content_hash, chunk_count=count)

    document = database.scalar(identity)
    if document is not None:
        return existing_result(document)
    if database.get(CareerProfile, payload.career_profile_id) is None:
        raise LookupError("Career profile not found")
    database.rollback()
    vectors = validate_vectors(provider.embed(chunks), len(chunks))

    # Serialize document creation for a career after embedding, without holding a
    # database connection open while the provider is processing the document.
    profile = database.get(CareerProfile, payload.career_profile_id, with_for_update=True)
    if profile is None:
        raise LookupError("Career profile not found")
    document = database.scalar(identity)
    if document is not None:
        return existing_result(document)
    document = CareerDocument(
        career_profile_id=profile.id, title=payload.title, publisher=payload.publisher,
        source_url=url, revision=payload.revision, published_on=payload.published_on,
        verified_on=payload.verified_on, content_hash=content_hash, source_text=source,
        embedding_model=provider.embedding_model, chunker_version=CHUNKER_VERSION,
    )
    database.add(document)
    database.flush()
    database.add_all(
        DocumentChunk(document_id=document.id, position=index, text=chunk, embedding=embedding)
        for index, (chunk, embedding) in enumerate(zip(chunks, vectors, strict=True), 1)
    )
    return IngestedDocument(id=document.id, content_hash=content_hash, chunk_count=len(chunks))


def live_sources():
    newer = aliased(CareerDocument)
    newer_exists = select(newer.id).where(
        newer.career_profile_id == CareerDocument.career_profile_id,
        newer.source_url == CareerDocument.source_url,
        newer.revision > CareerDocument.revision,
    ).exists()
    return CareerDocument.withdrawn_at.is_(None) & ~newer_exists


def available_careers(database: Session, profile_ids: list, embedding_model: str = EMBEDDING_MODEL) -> set:
    return set(database.scalars(select(CareerDocument.career_profile_id).where(
        CareerDocument.career_profile_id.in_(profile_ids),
        CareerDocument.embedding_model == embedding_model, live_sources(),
    ).distinct()))


def retrieve_evidence(
    database: Session, profile_id, vector: list[float], rank: int, minimum_similarity: float,
    embedding_model: str = EMBEDDING_MODEL,
) -> list[Evidence]:
    distance = DocumentChunk.embedding.cosine_distance(vector)
    candidates = database.execute(
        select(DocumentChunk.id, DocumentChunk.position, DocumentChunk.text, CareerDocument.id, CareerDocument.title,
               CareerDocument.publisher, CareerDocument.source_url, CareerDocument.revision, CareerDocument.published_on,
               CareerDocument.verified_on, CareerDocument.content_hash, distance.label("distance"))
        .join(CareerDocument)
        .where(CareerDocument.career_profile_id == profile_id, CareerDocument.embedding_model == embedding_model,
               live_sources(), distance <= 1 - minimum_similarity)
        .order_by(distance, CareerDocument.id, DocumentChunk.position).limit(EVIDENCE_LIMIT * 8)
    )
    evidence = []
    seen = set()
    for chunk_id, position, body, doc_id, title, publisher, url, revision, published, verified, digest, delta in candidates:
        if body in seen:
            continue
        seen.add(body)
        evidence.append(Evidence(
            citation_id=f"E{rank}-{len(evidence) + 1}", document_id=doc_id, chunk_id=chunk_id, title=title,
            publisher=publisher, source_url=url, revision=revision, published_on=published, verified_on=verified,
            content_hash=digest, position=position, similarity=round(max(-1, min(1, 1 - delta)), 6), text=body,
        ))
        if len(evidence) == EVIDENCE_LIMIT:
            break
    return evidence

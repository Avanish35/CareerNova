"""Capture the production retriever's passages before freezing a study bundle."""
import argparse
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from .experiment import indexed, rank_bundle, read_json, write_json
from .schemas import Career, Case, Protocol

from app.config import Settings
from app.recommendation_models import CareerProfile
from app.services.rag.documents import available_careers, retrieve_evidence
from app.services.rag.provider import ProviderUnavailable, build_provider


def capture(bundle, minimum):
    destination = bundle / "retrieval.json"
    if (bundle / "inputs.lock.json").exists() or destination.exists():
        raise ValueError("Capture into a new, unfrozen study bundle")
    config = Protocol.model_validate(read_json(bundle / "protocol.json"))
    settings = Settings()
    provider = build_provider(settings)
    if config.embedding_model != provider.embedding_model or not 0 <= minimum <= 1:
        raise ValueError("Use the production embedding model and a similarity threshold in [0, 1]")
    cases = indexed([Case.model_validate(row) for row in read_json(bundle / "cases.json")], lambda x: x.case_id)
    careers = indexed([Career.model_validate(row) for row in read_json(bundle / "catalogue.json")], lambda x: x.career_id)
    ranks, _, _ = rank_bundle(config, cases, careers)
    engine = create_engine(settings.database_url, isolation_level="REPEATABLE READ")
    output = []
    try:
        with Session(engine) as database:
            rows = database.scalars(select(CareerProfile).where(
                CareerProfile.catalogue_version == config.catalogue_version
            ))
            profiles = {row.key: row for row in rows}
            if set(profiles) != set(careers) or any(
                (row.title, row.description, row.targets) != (careers[key].title, careers[key].description, careers[key].targets)
                for key, row in profiles.items()
            ):
                raise ValueError("The frozen catalogue input differs from the database catalogue release")
            known = available_careers(database, [row.id for row in profiles.values()], provider.embedding_model)
            selected = sorted({row["career_id"] for arms in ranks.values()
                               for row in arms["D"][:config.explanation_top_k]
                               if profiles[row["career_id"]].id in known})
            queries = [f"{profiles[key].title}: India Classes 9 to 12, education streams, degrees, entrance examinations and skills"
                       for key in selected]
            vectors = dict(zip(selected, provider.embed(queries, query=True), strict=True))
            for case, arms in ranks.items():
                for row in arms["D"][:config.explanation_top_k]:
                    career = row["career_id"]
                    if career not in vectors:
                        continue
                    sources = retrieve_evidence(
                        database, profiles[career].id, vectors[career], row["rank"], minimum, provider.embedding_model,
                    )
                    output.extend({"case_id": case, "career_id": career, "source_id": source.citation_id,
                                   "position": i, "title": source.title, "text": source.text, "url": str(source.source_url),
                                   "publisher": source.publisher, "revision": source.revision,
                                   "content_hash": source.content_hash}
                                  for i, source in enumerate(sources[:config.evidence_limit], 1))
    finally:
        engine.dispose()
    write_json(bundle / "retrieval.capture.json", {"retrieval_version": config.retrieval_version,
                                                   "knowledge_base_version": config.knowledge_base_version,
                                                   "minimum_similarity": minimum, "embedding_model": provider.embedding_model})
    write_json(destination, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--minimum-similarity", type=float, required=True)
    args = parser.parse_args()
    try:
        capture(args.bundle, args.minimum_similarity)
    except (ValueError, ProviderUnavailable) as error:
        parser.exit(2, f"{error}\n")

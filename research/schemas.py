"""Schemas for de-identified research inputs and structured explanation stimuli."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

ID = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")]
Text = Annotated[str, Field(min_length=1, max_length=8000)]
FeatureMap = dict[str, dict[str, float] | None]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Protocol(Record):
    configuration_version: ID
    dataset_version: ID
    catalogue_version: ID
    knowledge_base_version: ID
    feature_version: ID
    algorithm_version: ID
    weights_version: ID
    weights: dict[str, float]
    seed: int = Field(ge=0, lt=2**32)
    cutoffs: list[Annotated[int, Field(ge=1)]] = Field(min_length=1)
    relevance_threshold: int = Field(ge=1, le=3)
    min_raters: int = Field(ge=2)
    bootstrap_replicates: int = Field(ge=0, le=100000)
    explanation_top_k: int = Field(ge=1)
    evidence_limit: int = Field(ge=1, le=8)
    retrieval_version: ID
    embedding_model: ID
    explanation_model: ID
    prompt_version: ID
    data_kind: Literal["synthetic_fixture", "approved_study"]


class Case(Record):
    case_id: ID
    school_class: int = Field(ge=9, le=12)
    features: FeatureMap


class Career(Record):
    career_id: ID
    title: Text
    description: Text
    targets: dict[str, dict[str, float]]


class Passage(Record):
    case_id: ID
    career_id: ID
    source_id: ID
    position: int = Field(ge=1)
    title: Text
    text: Text
    url: Annotated[str, Field(pattern=r"^https://[^\s]+$")]
    publisher: Text | None = None
    revision: int | None = Field(default=None, ge=1)
    content_hash: str | None = None


class Claim(Record):
    text: Text
    citation_ids: list[ID]


class Explanation(Record):
    summary: Text
    claims: list[Claim]


class Generation(Record):
    case_id: ID
    career_id: ID
    condition: Literal["E", "F"]
    input_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    output: Explanation | None
    error: Literal["provider_error", "invalid_output"] | None
    provider_model: str | None = None

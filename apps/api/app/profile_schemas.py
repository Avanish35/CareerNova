from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Role = Literal["student", "counsellor", "administrator", "researcher"]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Mark = Annotated[Decimal, Field(ge=0, max_digits=7, decimal_places=2)]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Account(BaseModel):
    id: UUID
    role: Role


class SubjectMark(RequestModel):
    subject: ShortText
    marks: Mark
    maximum_marks: Annotated[Mark, Field(gt=0)]

    @model_validator(mode="after")
    def check_range(self) -> Self:
        if self.marks > self.maximum_marks:
            raise ValueError("Marks cannot exceed maximum marks")
        return self


class ProfileInput(RequestModel):
    grade: Annotated[int, Field(strict=True, ge=9, le=12)]
    board: ShortText
    stream: ShortText | None = None
    interests: Annotated[list[ShortText], Field(max_length=12)] = Field(default_factory=list)
    marks: Annotated[list[SubjectMark], Field(max_length=20)] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_profile(self) -> Self:
        if self.grade < 11 and self.stream is not None:
            raise ValueError("Stream applies to Classes 11 and 12")
        subjects = {record.subject.casefold() for record in self.marks}
        if len(subjects) != len(self.marks):
            raise ValueError("Subjects must be unique")
        return self


class ProfileOutput(ProfileInput):
    updated_at: datetime


class StudentConsent(RequestModel):
    purpose: Literal["student_assent", "research_preference"]
    granted: Annotated[bool, Field(strict=True)]


class GuardianConsent(RequestModel):
    granted: Annotated[bool, Field(strict=True)]


class ConsentStatus(BaseModel):
    policy_version: str
    student_assent: bool = False
    guardian_authorisation: bool = False
    research_preference: bool = False

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class UserProfile(BaseModel):
    age: int | None = Field(default=None, ge=0, le=120)
    occupation: str | None = Field(default=None, max_length=100)
    annual_income_inr: int | None = Field(default=None, ge=0)
    gender: str | None = Field(default=None, max_length=30)
    location_type: Literal["rural", "urban", ""] | None = None
    state: str | None = Field(default=None, max_length=60)
    special_categories: list[str] = Field(default_factory=list, max_length=10)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    language: str = Field(default="auto", max_length=16)
    mode: Literal["schemes", "universal"] = "schemes"
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)
    profile: UserProfile | None = None


class ChatResponse(BaseModel):
    reply: str
    language: str
    provider: str
    mode: str = "schemes"
    recommended_schemes: list[dict] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)


class EligibilityRequest(BaseModel):
    scheme_id: str = Field(..., min_length=1)
    profile: UserProfile
    language: str = Field(default="en", max_length=16)


class EligibilityResponse(BaseModel):
    scheme_id: str
    scheme_name: str
    likely_eligible: bool
    reasons: list[str]
    conditions: list[dict] = Field(default_factory=list)
    needs_verification: list[str] = Field(default_factory=list)
    next_steps: list[str]
    ai_explanation: str | None = None


class QuizRequest(BaseModel):
    profile: UserProfile
    goals: list[str] = Field(default_factory=list, max_length=10)
    language: str = Field(default="en", max_length=16)


class QuizMatch(BaseModel):
    scheme: dict
    match_score: int
    reasons: list[str]


class QuizResponse(BaseModel):
    matches: list[QuizMatch]
    ai_summary: str | None = None


class FormAssistRequest(BaseModel):
    scheme_id: str = Field(..., min_length=1)
    profile: UserProfile | None = None
    extracted_fields: dict[str, str] = Field(default_factory=dict)
    available_documents: list[str] = Field(default_factory=list)
    language: str = Field(default="en", max_length=16)


class FormAssistResponse(BaseModel):
    scheme_id: str
    scheme_name: str
    document_checklist: list[dict]
    form_guide: str | None = None
    prefilled_summary: dict[str, str] = Field(default_factory=dict)


class SignupRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    email: EmailStr = Field(...)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 characters.")
        return cleaned

    @field_validator("password")
    @classmethod
    def password_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Password cannot be only spaces.")
        return value


class LoginRequest(BaseModel):
    email: EmailStr = Field(...)
    password: str = Field(..., min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: str
    created_at: datetime


class AuthResponse(BaseModel):
    user: UserOut


class MeResponse(BaseModel):
    user: UserOut | None = None

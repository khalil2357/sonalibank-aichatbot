"""Pydantic request/response models for the REST API (SRS section 7)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

T = TypeVar("T")
CategoryT = Literal["deposit", "loan", "service", "branch", "atm", "faq", "policy", "general"]
StatusT = Literal["pending", "approved", "rejected", "archived"]


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


# ----------------------------------------------------------------------------- chat
class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=1000)
    language: Literal["auto", "bn", "en"] = "auto"
    conversation_id: UUID | None = None

    @field_validator("message")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("message must not be blank")
        return v


class Citation(BaseModel):
    id: int
    title: str
    url: str | None
    category: str
    last_verified_at: str | None
    publication_date: str | None = None
    excerpt: str


class ChatResponse(BaseModel):
    answer: str
    language: str
    intent: str
    citations: list[Citation]
    last_verified: str | None
    refused: bool
    conversation_id: str | None
    message_id: str | None
    cached: bool = False
    timings: dict = {}


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: UUID
    rating: Literal["helpful", "not_helpful"]
    comment: str | None = Field(default=None, max_length=500)


class HistoryMessage(BaseModel):
    id: str
    role: str
    content: str
    language: str | None
    intent: str | None
    citations: list = []
    created_at: datetime


class ConversationOut(BaseModel):
    id: str
    title: str | None
    created_at: datetime
    updated_at: datetime
    messages: list[HistoryMessage] = []


# ----------------------------------------------------------------------------- auth
class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class MeOut(BaseModel):
    id: str
    username: str
    role: str
    csrf_required: bool = True


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    password: str = Field(min_length=12, max_length=128)
    role: Literal["viewer", "knowledge_admin", "super_admin"]


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["viewer", "knowledge_admin", "super_admin"] | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=12, max_length=128)


class UserOut(BaseModel):
    id: str
    username: str
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None
    locked: bool


# ----------------------------------------------------------------------------- documents
class DocumentOut(BaseModel):
    id: str
    category: str
    title: str
    description: str | None
    source_url: str | None
    source_type: str
    language: str
    status: str
    current_version: int
    approved_version: int | None
    has_pending_version: bool
    publication_date: date | None
    collected_at: datetime
    last_verified_at: datetime | None
    verified_by: str | None
    rejection_reason: str | None
    flags: dict
    extraction_status: str | None = None
    chunk_count: int | None = None
    record_count: int | None = None


class VersionOut(BaseModel):
    version: int
    content_hash: str
    raw_path: str | None
    extraction_status: str
    extraction_error: str | None
    created_at: datetime
    char_count: int
    text: str | None = None


class ReviewAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str | None = Field(default=None, max_length=1000)


class RejectAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=3, max_length=1000)


class DocumentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=1, max_length=300)
    category: CategoryT | None = None
    description: str | None = Field(default=None, max_length=2000)
    publication_date: date | None = None
    text: str | None = Field(default=None, min_length=20, max_length=200_000)


# ----------------------------------------------------------------------------- sources, collection, indexing
class SourceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(max_length=2000)
    category_hint: CategoryT | None = None


class SourcePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool | None = None
    category_hint: CategoryT | None = None


class SourceOut(BaseModel):
    id: str
    url: str
    host: str
    category_hint: str | None
    enabled: bool
    created_at: datetime


class CollectionRunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_pages: int = Field(default=100, ge=1, le=500)
    full: bool = False


class IndexRunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["full", "incremental"] = "incremental"

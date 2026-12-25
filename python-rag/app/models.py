import re
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

INVALID_FILENAME_PATTERN = r"[/\\\x00-\x1f\x7f-\x9f]"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ServiceContext(StrictModel):
    tenant_id: int = Field(gt=0)
    user_id: int = Field(gt=0)
    request_id: str
    kb_ids: list[int]
    department_ids: list[int] = []
    scope: list[str]

    def authorize(self, kb_id: int) -> None:
        from app.security import BoundaryError

        if kb_id not in self.kb_ids:
            raise BoundaryError("FORBIDDEN", "knowledge base is outside authorized scope", 403)


class DocumentRequest(StrictModel):
    task_id: int = Field(gt=0)
    knowledge_base_id: int = Field(gt=0)
    document_id: int = Field(gt=0)
    document_version: int = Field(ge=1)
    object_access_token: str = Field(min_length=1, max_length=16384)


class ReindexRequest(StrictModel):
    task_id: int = Field(gt=0)
    knowledge_base_id: int = Field(gt=0)
    operation: Literal["UPSERT", "REINDEX", "DELETE"]
    document_id: int | None = Field(default=None, gt=0)
    document_version: int | None = Field(default=None, ge=1)
    object_access_token: str | None = Field(default=None, min_length=1, max_length=16384)
    embedding_model_version: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def require_document_context(self) -> Self:
        if self.operation in {"UPSERT", "REINDEX"} and any(
            value is None
            for value in (self.document_id, self.document_version, self.object_access_token)
        ):
            raise ValueError("document version and object grant required")
        return self


class RetrieveRequest(StrictModel):
    question: str = Field(min_length=1, max_length=20000)
    top_k: int = Field(default=10, ge=1, le=50)


class ChatRequest(RetrieveRequest):
    stream: bool = False


class ObjectGrant(StrictModel):
    tenant_id: int = Field(gt=0)
    kb_id: int = Field(gt=0)
    doc_id: int = Field(gt=0)
    document_version: int = Field(ge=1)
    object_key: str
    download_url: str
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    filename: str = Field(
        min_length=1,
        max_length=255,
        json_schema_extra={"not": {"pattern": INVALID_FILENAME_PATTERN}},
    )
    visibility: Literal["TENANT", "DEPARTMENT", "USER"]
    department_id: int | None = Field(default=None, gt=0)
    user_id: int | None = Field(default=None, gt=0)

    @field_validator("filename")
    @classmethod
    def validate_filename(cls, value: str) -> str:
        if re.search(INVALID_FILENAME_PATTERN, value):
            raise ValueError("filename contains a path separator or control character")
        return value

    @model_validator(mode="after")
    def require_visibility_owner(self) -> Self:
        if self.visibility == "USER" and self.user_id is None:
            raise ValueError("user owner required")
        if self.visibility == "DEPARTMENT" and self.department_id is None:
            raise ValueError("department owner required")
        return self


def request_uuid(value: str) -> str:
    UUID(value)
    return value

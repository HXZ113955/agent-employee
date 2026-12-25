from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Validation may run before SecretStr conversion. Never include the raw env
    # mapping (which also contains service credentials) in exception text.
    model_config = SettingsConfigDict(extra="ignore", hide_input_in_errors=True)
    app_env: str = "dev"
    jwt_service_secret: str = ""
    jwt_service_key_id: str = "j2p-v1"
    jwt_service_previous_secret: str = ""
    jwt_service_previous_key_id: str = ""
    jwt_callback_secret: str = ""
    jwt_callback_key_id: str = "p2j-v1"
    redis_url: str = ""
    execution_encryption_key: str = ""
    qdrant_url: str = ""
    qdrant_path: str = ""
    qdrant_collection: str = "rag_mock_v1"
    minio_allowed_origins: list[str] = Field(default_factory=lambda: ["http://localhost:9000"])
    minio_bucket: str = "documents"
    java_callback_url: str = "http://localhost:8080/internal/rag/task-events"
    max_file_bytes: int = Field(default=20 * 1024 * 1024, ge=1024)
    max_pages: int = Field(default=200, ge=1)
    parse_timeout_seconds: int = Field(default=30, ge=1)
    chunk_size: int = Field(default=512, ge=64)
    chunk_overlap: int = Field(default=64, ge=0)
    worker_enabled: bool = False
    worker_poll_seconds: float = Field(default=1, gt=0)
    task_ttl_seconds: int = Field(default=86400, ge=600)
    provider: str = "mock"
    llm_provider: Literal["mock", "deepseek"] = "mock"
    deepseek_api_key: SecretStr = Field(default=SecretStr(""), repr=False)
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: Literal["deepseek-flash", "deepseek-v4-pro"] = "deepseek-flash"
    deepseek_timeout_seconds: float = Field(default=45, gt=0, le=120)
    deepseek_max_tokens: int = Field(default=1024, ge=128, le=4096)
    deepseek_max_response_bytes: int = Field(default=131072, ge=1024, le=1048576)
    deepseek_synthetic_tenant_ids: list[Annotated[int, Field(strict=True, gt=0)]] = Field(
        default_factory=list
    )

    @classmethod
    def from_env_file(cls, path: Path) -> "Settings":
        options: dict[str, Any] = {"_env_file": path, "_env_file_encoding": "utf-8"}
        return cls(**options)

    @model_validator(mode="after")
    def validate_boundary(self) -> "Settings":
        if self.provider != "mock":
            raise ValueError("only reviewed Mock embedding and reranker are enabled")
        if self.llm_provider == "deepseek":
            if not self.deepseek_api_key.get_secret_value().strip():
                raise ValueError("DeepSeek requires a locally configured API key")
            endpoint = urlsplit(self.deepseek_base_url)
            if (
                endpoint.scheme != "https"
                or endpoint.hostname != "api.deepseek.com"
                or endpoint.port not in {None, 443}
                or endpoint.username is not None
                or endpoint.password is not None
                or endpoint.path not in {"", "/", "/v1", "/v1/"}
                or endpoint.query
                or endpoint.fragment
            ):
                raise ValueError("DeepSeek endpoint must be the reviewed official HTTPS origin")
            self.deepseek_base_url = self.deepseek_base_url.rstrip("/")
            if self.app_env not in {"dev", "test"} or not self.deepseek_synthetic_tenant_ids:
                raise ValueError(
                    "DeepSeek is approved only for allowlisted synthetic dev/test tenants"
                )
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk overlap must be smaller than chunk size")
        if bool(self.jwt_service_previous_secret) != bool(self.jwt_service_previous_key_id):
            raise ValueError("previous service key and kid must be configured together")
        secrets = [
            s
            for s in (
                self.jwt_service_secret,
                self.jwt_service_previous_secret,
                self.jwt_callback_secret,
            )
            if s
        ]
        if any(len(s.encode()) < 32 for s in secrets) or len(set(secrets)) != len(secrets):
            raise ValueError("configured JWT secrets must be distinct and at least 32 bytes")
        if self.jwt_service_previous_key_id == self.jwt_service_key_id:
            raise ValueError("previous kid must be distinct")
        if self.redis_url and not self.execution_encryption_key:
            raise ValueError("Redis execution inbox requires a stable encryption key")
        if self.app_env not in {"dev", "test"}:
            if not all(
                (
                    self.jwt_service_secret,
                    self.jwt_callback_secret,
                    self.redis_url,
                    self.qdrant_url,
                    self.worker_enabled,
                    self.execution_encryption_key,
                )
            ):
                raise ValueError("deployed service requires both keys, Redis, Qdrant and Worker")
            if not self.java_callback_url.startswith("https://") or any(
                not origin.startswith("https://") for origin in self.minio_allowed_origins
            ):
                raise ValueError("deployed service requires TLS for objects and callbacks")
        return self

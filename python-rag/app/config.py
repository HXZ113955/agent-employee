from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="",
        extra="ignore",
        populate_by_name=True,
    )

    jwt_secret: str = Field(default="", validation_alias="JWT_SECRET")
    jwt_issuer: str = Field(default="java-api", validation_alias="JWT_ISSUER")
    jwt_audience: str = Field(default="python-rag", validation_alias="JWT_SERVICE_AUDIENCE")
    jwt_key_id: str = Field(default="java-api-v1", validation_alias="JWT_KEY_ID")
    jwt_algorithm: str = "HS256"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

from typing import List, Union
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class DefaultSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        frozen=True,
        env_nested_delimiter="__",
    )

class Settings(DefaultSettings):
    # Application settings
    app_version: str
    debug: bool
    environment: str
    service_name: str

    # PostgreSQL configuration
    postgres_database_url: str
    postgres_echo_sql: bool
    postgres_pool_size: int
    postgres_max_overflow: int

    # OpenSearch configuration
    opensearch_host: str

    # Ollama configuration
    ollama_host: str
    ollama_models: Union[str, List[str]]
    ollama_default_model: str
    ollama_timeout: int

    @field_validator("ollama_models", mode="before")
    @classmethod
    def parse_ollama_models(cls, v):
        # Parse comma-separated string into list of models.
        if isinstance(v, str):
            return [model.strip() for model in v.split(",") if model.strip()]
        return v


def get_settings() -> Settings:
    return Settings()
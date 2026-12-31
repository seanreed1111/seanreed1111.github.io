"""All configuration, read once when a command starts."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class LoopSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MUTATION_", frozen=True)

    allowed_unnoticed: int = Field(default=0, ge=0)
    max_rounds: int = Field(default=3, ge=1)

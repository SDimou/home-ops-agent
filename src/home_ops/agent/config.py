from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AgentSettings(BaseSettings):
    """The provider's API key is not here: its own library reads it from the environment."""

    model_config = SettingsConfigDict(env_prefix="HOME_OPS_AGENT_", extra="ignore")

    model: str = "anthropic:claude-haiku-5-5"  # provider:model
    mcp_url: str = "http://127.0.0.1:8000/mcp"
    timezone: str = "Europe/Athens"
    max_steps: Annotated[int, Field(ge=2, le=20)] = 8  # model calls per question
    max_tool_calls: Annotated[int, Field(ge=1, le=40)] = 12
    max_output_tokens: Annotated[int, Field(ge=1024, le=32000)] = 8000  # per model call

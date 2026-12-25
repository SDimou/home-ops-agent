from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HOME_OPS_", env_file=".env", extra="ignore")

    mode: Literal["fake", "live"] = "fake"
    transport: Literal["stdio", "http"] = "stdio"
    host: str = "127.0.0.1"
    port: int = 8000

    ha_url: str = ""
    ha_token: SecretStr = SecretStr("")
    adguard_url: str = ""
    adguard_user: str = ""
    adguard_password: SecretStr = SecretStr("")

    deny_entities: list[str] = []

    @model_validator(mode="after")
    def live_needs_home_assistant(self) -> "Settings":
        if self.mode == "live" and not (self.ha_url and self.ha_token.get_secret_value()):
            raise ValueError("live mode needs HOME_OPS_HA_URL and HOME_OPS_HA_TOKEN")
        return self

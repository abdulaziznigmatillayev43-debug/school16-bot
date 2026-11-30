from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    bot_token: str
    admin_ids_raw: str = Field(default="", validation_alias="ADMIN_IDS")
    use_webhook: bool = False
    webhook_url: str = ""
    webhook_secret: str = "change_me"
    database_url: str
    redis_url: str = ""
    jwt_secret: str = "change_me"
    jwt_expire_minutes: int = 60
    api_admin_password: str = ""
    log_level: str = "INFO"
    # AI (bittasi yetarli). Bo'sh bo'lsa AI modullar o'chiq, tarjimon esa baribir ishlaydi
    ai_provider: str = ""
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""
    anthropic_model: str = "claude-haiku-5-5"
    openai_model: str = "gpt-4o-mini"
    gemini_model: str = "gemini-2.0-flash"
    ai_daily_limit: int = 30
    throttle_limit: int = 15

    @property
    def admin_ids(self) -> set[int]:
        return {int(x) for x in self.admin_ids_raw.replace(" ", "").split(",") if x.strip().isdigit()}


settings = Settings()  # type: ignore[call-arg]

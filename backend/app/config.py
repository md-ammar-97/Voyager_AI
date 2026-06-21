from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # LLM
    groq_api_key: str = ""
    groq_model_frontier: str = "llama-3.3-70b-versatile"
    groq_model_fast: str = "llama-3.1-8b-instant"

    # Cerebras fallback (used when Groq is rate-limited or unreachable)
    cerebras_api_key: str = ""
    cerebras_model: str = "gpt-oss-120b"

    # Database
    database_url: str = "postgresql://voyager:voyager@localhost:5432/voyager"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # API
    secret_key: str = "dev-secret-change-in-production-32ch"
    cors_origins: str = "http://localhost:5173"
    api_base_url: str = "http://localhost:8000"
    frontend_base_url: str = "http://localhost:5173"

    # Tool providers
    serper_api_key: str = ""
    google_maps_api_key: str = ""
    hotel_api_key: str = ""
    fx_api_key: str = ""

    # OpenRouteService (replaces Google Maps routing when google_maps_api_key is absent)
    ors_api_key: str = ""
    ors_base_url: str = "https://api.openrouteservice.org"

    # OTA / Live Pricing (Epic R15 + R18)
    amadeus_client_id: str = ""
    amadeus_client_secret: str = ""
    open_exchange_rates_app_id: str = ""

    # In-trip flight tracking
    flightaware_api_key: str = ""
    opensky_client_id: str = ""
    opensky_client_secret: str = ""

    # Delivery
    resend_api_key: str = ""
    from_email: str = "plans@voyager.ai"
    from_name: str = "Voyager AI"
    telegram_bot_token: str = ""
    telegram_bot_username: str = "voyagerai_mcp_bot"
    telegram_webhook_url: str = ""
    telegram_webhook_path: str = "/webhook"
    telegram_webhook_port: int = 8443
    telegram_webhook_secret_token: str = ""

    # Images
    pexels_api_key: str = ""

    # B2B partner management (Epic B2B)
    partner_admin_token: str = ""

    # Cost controls
    max_cost_per_request_usd: float = 1.20
    free_tier_plans_per_day: int = 3

    # Environment
    environment: str = "development"
    log_level: str = "INFO"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",")]

    class Config:
        env_file = ".env"
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    return Settings()

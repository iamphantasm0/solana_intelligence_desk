from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

VALID_SIWS_CHAIN_IDS = {
    "mainnet",
    "testnet",
    "devnet",
    "localnet",
    "solana:mainnet",
    "solana:testnet",
    "solana:devnet",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    COINGECKO_API_KEY: SecretStr
    CG_BASE_URL: str = "https://pro-api.coingecko.com/api/v3"
    CG_RATE_LIMIT_PER_MIN: int = 400
    CG_MONTHLY_BUDGET: int = 500000
    CG_SCHEDULED_MONTHLY_CAP: int = 30000
    CG_INTERACTIVE_HOURLY_CAP: int = 1500
    # Jupiter Swap API V2, used quote-only (market-depth estimates). No key: the depth route
    # reports the Jupiter route as unavailable instead of calling.
    JUPITER_API_KEY: SecretStr | None = None
    JUPITER_BASE_URL: str = "https://api.jup.ag"
    JUPITER_RATE_LIMIT_PER_SEC: int = 1  # free key: 1 req/s; live calls are paced to this
    CORE_SET_SIZE: int = 100
    WATCH_REFRESH_CAP: int = 10
    DATABASE_URL: str = "postgresql+asyncpg://sid:sid@localhost:5432/sid"
    REDIS_URL: str = "redis://localhost:6379/0"
    PUBLIC_BASE_URL: str = "http://localhost:3000"
    PUBLIC_DOMAIN: str = "localhost:3000"
    SIWS_CHAIN_ID: str = "mainnet"
    SESSION_TTL_SECONDS: int = 604800
    ENV: Literal["dev", "test", "prod"] = "dev"
    # Header carrying the client IP for rate limiting. Use "cf-connecting-ip" if the domain
    # is Cloudflare-proxied. Extraction itself is implemented in Task 1.4.
    CLIENT_IP_HEADER: str = "x-forwarded-for"
    # Proxies allowed to set that header: the host Caddy reaches the api container via the
    # docker bridge (172.16.0.0/12).
    TRUSTED_PROXY_HOSTS: list[str] = ["127.0.0.1", "::1", "172.16.0.0/12"]

    @field_validator("SIWS_CHAIN_ID")
    @classmethod
    def _check_chain_id(cls, v: str) -> str:
        if v not in VALID_SIWS_CHAIN_IDS:
            raise ValueError("invalid SIWS_CHAIN_ID")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()

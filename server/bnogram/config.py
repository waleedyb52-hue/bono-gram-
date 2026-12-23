"""Settings from the environment (prefix BN_). Secrets are never given defaults that work in production."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BN_", env_file=".env", extra="ignore")

    env: str = "dev"                                   # dev | test | prod
    database_url: str = f"sqlite:///{ROOT / 'bnogram.db'}"
    public_url: str = "http://localhost:8000"          # where people reach the server; used for payment return links
    cors_origins: list[str] = Field(default_factory=list)
    timezone: str = "Asia/Riyadh"                      # the free try renews on the 1st of each month here

    price_halalas: int = 10000                         # 100.00 SAR
    currency: str = "SAR"
    period_days: int = 30
    free_per_month: int = 1
    paid_per_hour: int = 60                            # unlimited for people, not for scripts

    session_days: int = 30
    max_upload_mb: float = 12
    max_pixels: int = 50_000_000
    analysis_workers: int = 2                          # photos measured at the same time

    moyasar_secret_key: str = ""                       # sk_test_... or sk_live_...
    moyasar_webhook_token: str = ""                    # the "Secret Token" set on the webhook in the Moyasar dashboard
    moyasar_api: str = "https://api.moyasar.com/v1"

    keep_training_photos: bool = False                 # store photos people agree to share, to retrain the models
    data_dir: Path = ROOT / "data"
    roast_model: Path = ROOT / "models" / "roast.json"
    roast_model_sha256: str = ""                       # pin the model file; empty = take the one in models/roast.sha256

    def check(self) -> None:
        if self.env == "prod":
            missing = [k for k in ("moyasar_secret_key", "moyasar_webhook_token") if not getattr(self, k)]
            if missing:
                raise RuntimeError("missing settings for production: " + ", ".join("BN_" + k.upper() for k in missing))
            if not self.public_url.startswith("https://"):
                raise RuntimeError("BN_PUBLIC_URL must be https:// in production")
            if len(self.moyasar_webhook_token) < 24:
                raise RuntimeError("BN_MOYASAR_WEBHOOK_TOKEN must be at least 24 characters")


@lru_cache
def settings() -> Settings:
    return Settings()

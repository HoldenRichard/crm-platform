from __future__ import annotations
import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "").strip()
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0").strip()
    app_base_url: str = os.getenv("APP_BASE_URL", "http://localhost:8000").strip()

    sms_provider: str = os.getenv("SMS_PROVIDER", "twilio").strip()
    twilio_account_sid: str = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    twilio_auth_token: str = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    twilio_from_number: str = os.getenv("TWILIO_FROM_NUMBER", "").strip()

    kinde_issuer_url: str = os.getenv("KINDE_ISSUER_URL", "").strip()
    # Set to your API's audience string in Kinde (e.g. your API URL).
    # Required for real texting. Only stub mode may leave it empty, which skips the check.
    kinde_audience: str = os.getenv("KINDE_AUDIENCE", "").strip()

    allowed_origins: list = None  # type: ignore

    def __post_init__(self):
        raw = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:3001").strip()
        object.__setattr__(self, "allowed_origins", [o.strip() for o in raw.split(",") if o.strip()])


settings = Settings()

_missing = [
    name for name, val in [
        ("DATABASE_URL", settings.database_url),
        ("KINDE_ISSUER_URL", settings.kinde_issuer_url),
        # Without it, a token issued for any other app under the same Kinde account is accepted.
        ("KINDE_AUDIENCE", settings.kinde_audience or settings.sms_provider.lower() == "stub"),
    ]
    if not val
]

if _missing:
    raise RuntimeError(
        f"Required environment variable(s) not set: {', '.join(_missing)}. "
        "Copy .env.example to .env and configure them."
    )

if settings.sms_provider.lower() == "twilio":
    _twilio_missing = [
        name for name, val in [
            ("TWILIO_ACCOUNT_SID", settings.twilio_account_sid),
            ("TWILIO_AUTH_TOKEN", settings.twilio_auth_token),
            ("TWILIO_FROM_NUMBER", settings.twilio_from_number),
        ]
        if not val
    ]
    if _twilio_missing:
        raise RuntimeError(
            f"SMS_PROVIDER=twilio but missing: {', '.join(_twilio_missing)}"
        )

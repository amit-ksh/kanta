from pathlib import Path
from typing import Literal

from pydantic import Field, PositiveFloat, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
API_ROOT = Path(__file__).resolve().parents[1]
SIE_CHAT_DEFAULT = "Qwen/Qwen3.8-27B-FP8"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    database_url: str = "postgresql+psycopg://freight:freight@localhost:5432/freight"

    # Neon / Render hand out postgres:// or postgresql:// URLs (often with ?sslmode=require).
    # The app uses psycopg 3, so normalise to postgresql+psycopg://.
    db_pool_size: int = Field(default=3, ge=1)
    db_max_overflow: int = Field(default=2, ge=0)
    db_pool_recycle_s: int = Field(default=240, ge=0)

    offline_mode: Literal['auto', '1', '0'] = 'auto'

    sie_api_key: str = ''
    sie_base_url: str = ""

    wa_phone_number_id: str = ""
    wa_business_account_id: str = ""
    wa_access_token: str = ""
    wa_app_secret: str = ""
    wa_verify_token: str = ""
    wa_api_version: str = "v21.0"
    # Optional "msisdn=CODE" comma list mapping tester phones to transporters (code or id).
    wa_test_sender_map: str = ""
    # Twilio WhatsApp sandbox (second live channel). WA_PROVIDER picks the default provider.
    wa_provider: Literal["meta", "twilio"] = "meta"
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_from: str = ""  # e.g. whatsapp:+14155238886
    # Exact public URL Twilio posts to (signature validation behind ngrok), e.g. https://x.ngrok.app/webhooks/twilio
    twilio_webhook_url: str = ""

    llm_decide_model: str = f"sie:{SIE_CHAT_DEFAULT}"
    llm_reply_model: str = f"sie:{SIE_CHAT_DEFAULT}"
    decide_engine: Literal["llm", "gliner-decide", "rules", "template"] = "llm"
    match_rerank: bool = True
    model_timeout_s: PositiveFloat = 60
    llm_fallback_model: str = ""
    openai_compat_base_url: str = "https://openrouter.ai/api/v1"
    openai_compat_api_key: str = ""
    anthropic_api_key: str = ""

    # SIE model ids (override via env; run scripts/sie_probe.py to check the catalog)
    sie_embed_model: str = "BAAI/bge-m3"
    sie_rerank_model: str = "Qwen/Qwen3-Reranker-0.6B"
    sie_ocr_model: str = "zai-org/GLM-OCR"
    sie_doc_model: str = "docling"
    sie_classify_model: str = "knowledgator/gliclass-instruct-large-v1.0"
    sie_extract_model: str = "fastino/gliner2-large-v1"
    sie_stt_model: str = "openai/whisper-large-v3-turbo"
    sie_chat_model: str = SIE_CHAT_DEFAULT
    sie_extract_llm_model: str = SIE_CHAT_DEFAULT
    sie_translate_model: str = Field(default_factory=lambda values: values["sie_chat_model"])
    sie_guard_model: str = "Qwen/Qwen3Guard-Gen-4B"
    sie_pii_model: str = "superlinked/pii-redact"
    embedding_dim: int = 1024

    upload_dir: str = "data/uploads"
    # "disk": files under upload_dir (default). "db": bytes in the stored_file table (Render's
    # free disk is wiped on every restart). Existing disk paths stay readable under either.
    storage_backend: Literal["disk", "db"] = "disk"
    # Extra allowed browser origins, comma separated (PUBLIC_WEB_URL is always allowed).
    cors_origins: str = ""
    public_web_url: str = "http://localhost:3000"
    public_link_secret: str = "dev-only-public-link-secret-change-me"
    inbound_quiet_seconds: float = Field(default=15, ge=0)
    public_upload_max_bytes: int = 15 * 1024 * 1024
    # Login wall. AUTH_USERS: ";"-separated "username:scrypt$N$r$p$salt$hash:Display Name" (see
    # scripts/make_user.py). Empty = auth disabled (local dev). AUTH_SECRET signs session tokens.
    auth_users: str = ""
    auth_secret: str = ""
    auth_session_hours: float = Field(default=12, gt=0)
    auth_token_version: int = 1
    # Our own company, allowed to appear in outgoing messages (optional).
    company_name: str = ""
    company_gstin: str = ""

    @field_validator("database_url")
    @classmethod
    def _normalise_database_url(cls, value: str) -> str:
        value = value.strip()
        for prefix in ("postgresql+psycopg2://", "postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix):]
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        origins = ["http://localhost:3000", self.public_web_url.rstrip("/")]
        origins += [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
        return list(dict.fromkeys(origins))

    @property
    def offline(self) -> bool:
        return self.offline_mode == '1' or (self.offline_mode == 'auto' and not self.sie_api_key)

    @property
    def upload_path(self) -> Path:
        p = Path(self.upload_dir)
        return p if p.is_absolute() else REPO_ROOT / p


settings = Settings()

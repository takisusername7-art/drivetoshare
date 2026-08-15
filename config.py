from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv


DuplicateMode = Literal["rename", "replace", "allow"]
OrganizationMode = Literal["none", "type", "date"]
UpdateMode = Literal["polling", "webhook"]


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    telegram_api_base_url: str
    telegram_api_id: int
    telegram_api_hash: str
    local_bot_api: bool
    local_bot_api_binary: str
    local_bot_api_port: int
    local_bot_api_data_directory: Path
    local_bot_api_temp_directory: Path
    owner_telegram_id: int | None
    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str
    temp_directory: Path
    max_concurrent_uploads: int
    upload_chunk_size: int
    duplicate_mode: DuplicateMode
    auto_create_folders: bool
    organization_mode: OrganizationMode
    update_mode: UpdateMode
    webhook_url: str | None
    webhook_secret: str | None
    oauth_state_ttl_seconds: int
    application_name: str
    log_level: str
    local_bot_api_start_timeout_seconds: int

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        if not token:
            raise ValueError("TELEGRAM_BOT_TOKEN is required")

        api_id = _required_int("TELEGRAM_API_ID")
        api_hash = os.getenv("TELEGRAM_API_HASH", "").strip()
        if not api_hash:
            raise ValueError("TELEGRAM_API_HASH is required for the Local Bot API server")

        base_url = _telegram_api_base_url()
        local_mode = _bool_env("LOCAL_BOT_API", True)
        if local_mode and not _is_local_base_url(base_url):
            raise ValueError(
                "LOCAL_BOT_API=true requires TELEGRAM_API_BASE_URL to point to the local server, "
                "for example http://127.0.0.1:8081"
            )
        if not local_mode and base_url != "https://api.telegram.org":
            raise ValueError("When LOCAL_BOT_API=false, TELEGRAM_API_BASE_URL must be https://api.telegram.org")

        owner_id = _optional_int("OWNER_TELEGRAM_ID")
        client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
        client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
        redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "").strip()
        if not client_id or not client_secret or not redirect_uri:
            raise ValueError("GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI are required")
        if not redirect_uri.startswith(("https://", "http://localhost", "http://127.0.0.1")):
            raise ValueError("GOOGLE_REDIRECT_URI must be HTTPS, localhost, or 127.0.0.1")

        duplicate_mode = os.getenv("DUPLICATE_MODE", "rename").strip().lower()
        if duplicate_mode not in {"rename", "replace", "allow"}:
            raise ValueError("DUPLICATE_MODE must be rename, replace, or allow")
        organization_mode = os.getenv("ORGANIZATION_MODE", "none").strip().lower()
        if organization_mode not in {"none", "type", "date"}:
            raise ValueError("ORGANIZATION_MODE must be none, type, or date")
        update_mode = os.getenv("UPDATE_MODE", "polling").strip().lower()
        if update_mode not in {"polling", "webhook"}:
            raise ValueError("UPDATE_MODE must be polling or webhook")
        webhook_url = os.getenv("WEBHOOK_URL", "").strip() or None
        webhook_secret = os.getenv("WEBHOOK_SECRET", "").strip() or None
        if update_mode == "webhook" and (not webhook_url or not webhook_url.startswith("https://")):
            raise ValueError("WEBHOOK_URL must be HTTPS when UPDATE_MODE=webhook")
        if update_mode == "webhook" and (not webhook_secret or len(webhook_secret) < 16):
            raise ValueError("WEBHOOK_SECRET must be at least 16 characters when UPDATE_MODE=webhook")

        chunk_size = int(os.getenv("UPLOAD_CHUNK_SIZE", str(8 * 1024 * 1024)))
        if chunk_size < 256 * 1024 or chunk_size % (256 * 1024) != 0:
            raise ValueError("UPLOAD_CHUNK_SIZE must be a multiple of 256 KiB and at least 256 KiB")

        return cls(
            telegram_bot_token=token,
            telegram_api_base_url=base_url,
            telegram_api_id=api_id,
            telegram_api_hash=api_hash,
            local_bot_api=local_mode,
            local_bot_api_binary=os.getenv("LOCAL_BOT_API_BINARY", "/usr/local/bin/telegram-bot-api").strip(),
            local_bot_api_port=max(1, int(os.getenv("LOCAL_BOT_API_PORT", "8081"))),
            local_bot_api_data_directory=Path(
                os.getenv("LOCAL_BOT_API_DATA_DIRECTORY", "/tmp/telegram-bot-api-data")
            ).expanduser(),
            local_bot_api_temp_directory=Path(
                os.getenv("LOCAL_BOT_API_TEMP_DIRECTORY", "/tmp/telegram-bot-api-temp")
            ).expanduser(),
            owner_telegram_id=owner_id,
            google_client_id=client_id,
            google_client_secret=client_secret,
            google_redirect_uri=redirect_uri,
            temp_directory=Path(os.getenv("TEMP_DIRECTORY", "/tmp/telegram-drive-bot")).expanduser(),
            max_concurrent_uploads=max(1, int(os.getenv("MAX_CONCURRENT_UPLOADS", "1"))),
            upload_chunk_size=chunk_size,
            duplicate_mode=duplicate_mode,  # type: ignore[arg-type]
            auto_create_folders=_bool_env("AUTO_CREATE_FOLDERS", False),
            organization_mode=organization_mode,  # type: ignore[arg-type]
            update_mode=update_mode,  # type: ignore[arg-type]
            webhook_url=webhook_url,
            webhook_secret=webhook_secret,
            oauth_state_ttl_seconds=max(60, int(os.getenv("OAUTH_STATE_TTL_SECONDS", "900"))),
            application_name=os.getenv("APPLICATION_NAME", "Telegram Drive Bot").strip(),
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
            local_bot_api_start_timeout_seconds=max(10, int(os.getenv("LOCAL_BOT_API_START_TIMEOUT_SECONDS", "60"))),
        )


def _telegram_api_base_url() -> str:
    explicit = os.getenv("TELEGRAM_API_BASE_URL", "").strip()
    return explicit.rstrip("/") if explicit else "http://127.0.0.1:8081"


def _is_local_base_url(value: str) -> bool:
    return value.startswith(("http://127.0.0.1", "http://localhost"))


def _required_int(name: str) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        raise ValueError(f"{name} is required")
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def _optional_int(name: str) -> int | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}

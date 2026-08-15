from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from services.memory_store import UploadRecord

logger = logging.getLogger(__name__)


class LocalUploadHistory:
    """Best-effort local JSON history for upload metadata only.

    The file never contains Google refresh tokens or Telegram credentials. It is
    intentionally ephemeral on Render unless a persistent disk is configured.
    """

    def __init__(self, path: Path, per_user_limit: int = 100) -> None:
        self.path = path
        self.per_user_limit = max(1, per_user_limit)
        self._rows: dict[str, dict[str, Any]] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                self._rows = {
                    str(key): value
                    for key, value in payload.items()
                    if isinstance(value, dict)
                }
        except (OSError, ValueError, TypeError):
            logger.warning("Could not load local upload history from %s", self.path, exc_info=True)
            self._rows = {}

    def upsert(self, record: UploadRecord) -> None:
        self._rows[str(record.id)] = self._serialize(record)
        self._trim_user(record.telegram_user_id)
        self.flush()

    def records_for_user(self, telegram_user_id: int) -> list[dict[str, Any]]:
        rows = [
            row for row in self._rows.values()
            if int(row.get("telegram_user_id", -1)) == telegram_user_id
        ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[: self.per_user_limit]

    def flush(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(self.path.suffix + ".tmp")
            temporary.write_text(
                json.dumps(self._rows, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temporary.replace(self.path)
        except OSError:
            logger.warning("Could not save local upload history to %s", self.path, exc_info=True)

    def _trim_user(self, telegram_user_id: int) -> None:
        rows = [
            (key, row) for key, row in self._rows.items()
            if int(row.get("telegram_user_id", -1)) == telegram_user_id
        ]
        rows.sort(key=lambda pair: str(pair[1].get("created_at", "")), reverse=True)
        for key, _ in rows[self.per_user_limit :]:
            self._rows.pop(key, None)

    @staticmethod
    def _serialize(record: UploadRecord) -> dict[str, Any]:
        data = asdict(record)
        data["created_at"] = _iso(record.created_at)
        data["completed_at"] = _iso(record.completed_at)
        return data


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None

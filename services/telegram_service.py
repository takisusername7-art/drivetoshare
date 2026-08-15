from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from telegram import Bot, Message

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TelegramFileInfo:
    file_id: str
    unique_id: str
    filename: str
    mime_type: str
    size_bytes: int | None


class TelegramFileService:
    def extract_file(self, message: Message) -> TelegramFileInfo | None:
        if message.document:
            item = message.document
            return TelegramFileInfo(
                file_id=item.file_id,
                unique_id=item.file_unique_id,
                filename=item.file_name or f"file_{item.file_unique_id}.bin",
                mime_type=item.mime_type or "application/octet-stream",
                size_bytes=item.file_size,
            )
        if message.video:
            item = message.video
            return TelegramFileInfo(
                file_id=item.file_id,
                unique_id=item.file_unique_id,
                filename=item.file_name or f"video_{item.file_unique_id}.mp4",
                mime_type=item.mime_type or "video/mp4",
                size_bytes=item.file_size,
            )
        if message.audio:
            item = message.audio
            return TelegramFileInfo(
                file_id=item.file_id,
                unique_id=item.file_unique_id,
                filename=item.file_name or f"audio_{item.file_unique_id}.mp3",
                mime_type=item.mime_type or "audio/mpeg",
                size_bytes=item.file_size,
            )
        if message.animation:
            item = message.animation
            extension = ".mp4" if (item.mime_type or "").startswith("video/") else ".gif"
            return TelegramFileInfo(
                file_id=item.file_id,
                unique_id=item.file_unique_id,
                filename=item.file_name or f"animation_{item.file_unique_id}{extension}",
                mime_type=item.mime_type or "video/mp4",
                size_bytes=item.file_size,
            )
        if message.voice:
            item = message.voice
            return TelegramFileInfo(
                file_id=item.file_id,
                unique_id=item.file_unique_id,
                filename=f"voice_{item.file_unique_id}.ogg",
                mime_type=item.mime_type or "audio/ogg",
                size_bytes=item.file_size,
            )
        if message.video_note:
            item = message.video_note
            return TelegramFileInfo(
                file_id=item.file_id,
                unique_id=item.file_unique_id,
                filename=f"video_note_{item.file_unique_id}.mp4",
                mime_type="video/mp4",
                size_bytes=item.file_size,
            )
        if message.photo:
            item = message.photo[-1]
            return TelegramFileInfo(
                file_id=item.file_id,
                unique_id=item.file_unique_id,
                filename=f"photo_{item.file_unique_id}.jpg",
                mime_type="image/jpeg",
                size_bytes=item.file_size,
            )
        return None

    async def download(self, bot: Bot, info: TelegramFileInfo, destination: Path) -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        telegram_file = await bot.get_file(info.file_id)
        source_path = Path(telegram_file.file_path) if telegram_file.file_path else None

        # In Local Bot API mode getFile returns an absolute path in the same
        # container. Move it instead of copying a second full-size file.
        if source_path is not None and source_path.is_file() and source_path != destination:
            try:
                source_path.replace(destination)
            except OSError:
                await telegram_file.download_to_drive(
                    custom_path=destination,
                    read_timeout=7200,
                    write_timeout=7200,
                    connect_timeout=60,
                    pool_timeout=60,
                )
                try:
                    source_path.unlink(missing_ok=True)
                except OSError:
                    logger.warning("Could not remove Local Bot API source file %s", source_path)
        else:
            await telegram_file.download_to_drive(
                custom_path=destination,
                read_timeout=7200,
                write_timeout=7200,
                connect_timeout=60,
                pool_timeout=60,
            )

        if not destination.exists():
            raise IOError("Telegram reported a successful download but no local file was created")
        return destination

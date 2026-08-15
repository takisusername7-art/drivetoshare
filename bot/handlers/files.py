import logging

from telegram import Update
from telegram.ext import ContextTypes

from bot.middleware.auth import require_owner
from config import Settings
from services.memory_store import InMemoryStore
from services.telegram_service import TelegramFileService
from services.upload_queue import UploadQueueManager

logger = logging.getLogger(__name__)


async def file_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_owner(update, context):
        return
    message = context_message = update.effective_message
    if message is None or update.effective_chat is None or update.effective_user is None:
        return
    data = context.application.bot_data
    settings: Settings = data["settings"]
    store: InMemoryStore = data["store"]
    telegram_service: TelegramFileService = data["telegram_service"]
    queue: UploadQueueManager = data["upload_queue"]
    info = telegram_service.extract_file(message)
    if info is None:
        return

    drive_settings = store.get_or_create_drive_settings(update.effective_user.id, {
        "duplicate_mode": settings.duplicate_mode,
        "auto_create_folders": settings.auto_create_folders,
        "organization_mode": settings.organization_mode,
    })
    if not drive_settings.folder_id:
        await message.reply_text("Select a Google Drive folder first with /drive, then send the file again.")
        return
    record = store.create_upload(
        telegram_user_id=update.effective_user.id,
        telegram_chat_id=update.effective_chat.id,
        telegram_message_id=message.message_id,
        telegram_file_id=info.file_id,
        filename=info.filename,
        mime_type=info.mime_type,
        size_bytes=info.size_bytes,
        target_folder_id=drive_settings.folder_id,
        target_folder_name=drive_settings.folder_name,
    )
    try:
        await queue.enqueue(record.id, info, update.effective_chat.id)
    except Exception:
        logger.exception("Could not enqueue upload %s", record.id)
        store.update_upload(record.id, status="failed", error_message="Upload queue unavailable")
        await message.reply_text("The upload queue is unavailable. Please try again shortly.")
        return
    size_text = f" ({_format_size(info.size_bytes)})" if info.size_bytes else ""
    await message.reply_text(f"Queued {info.filename}{size_text}. Position: {queue.queued_count}")


def _format_size(size: int | None) -> str:
    if not size:
        return ""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.2f} {unit}"
        value /= 1024
    return f"{size} B"

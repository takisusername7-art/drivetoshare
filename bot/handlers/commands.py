import logging
import re

from telegram import Update
from telegram.ext import ContextTypes

from bot.keyboards.drive import drive_menu, folder_list, main_menu, settings_menu
from bot.middleware.auth import require_owner
from google_drive.drive import DriveApiError
from services.files_report import build_files_xlsx
from services.memory_store import InMemoryStore

logger = logging.getLogger(__name__)
FOLDER_LINK_RE = re.compile(r"drive\.google\.com/(?:drive/u/\d+/|drive/)folders/([A-Za-z0-9_-]+)")


def _services(context: ContextTypes.DEFAULT_TYPE):
    data = context.application.bot_data
    return data["settings"], data["store"], data["drive_auth"], data["drive_service"], data["upload_queue"]


def _user_id(update: Update) -> int:
    if not update.effective_user:
        raise ValueError("Telegram user is unavailable")
    return update.effective_user.id


def _settings_for(context, user_id: int):
    settings, store, *_ = _services(context)
    return store.get_or_create_drive_settings(user_id, {
        "duplicate_mode": settings.duplicate_mode,
        "auto_create_folders": settings.auto_create_folders,
        "organization_mode": settings.organization_mode,
    })


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_owner(update, context):
        return
    _, _, auth, _, _ = _services(context)
    await update.effective_message.reply_text(
        "Google Drive Upload Bot\n\n"
        "Send me a document, video, image, audio file, or another Telegram file. "
        "It will be uploaded to your selected Google Drive folder.\n\n"
        "Use /connect to connect Google Drive and /drive to choose a folder.",
        reply_markup=main_menu(),
    )
    if not await auth.is_connected(_user_id(update)):
        await update.effective_message.reply_text("Google Drive is not connected yet. Use /connect.")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_owner(update, context):
        return
    await update.effective_message.reply_text(
        "Commands\n\n"
        "/start — open the menu\n/connect — connect your Google Drive\n"
        "/drive — manage your Drive folder\n/folder — show the selected folder\n"
        "/newfolder — create a folder\n/status — show uploads\n/files — download an Excel report\n"
        "/settings — upload settings\n"
        "/disconnect — disconnect Google Drive\n/cancel — cancel the current action\n\n"
        "Each Telegram user has an independent in-memory Google Drive connection. "
        "After a service restart, connect again."
    )


async def connect_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_owner(update, context):
        return
    _, _, auth, _, _ = _services(context)
    url = await auth.build_authorization_url(_user_id(update))
    await update.effective_message.reply_text(
        "Open this Google authorization link:\n\n" + url,
        disable_web_page_preview=True,
    )


async def drive_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_owner(update, context):
        return
    _, _, auth, _, _ = _services(context)
    user_id = _user_id(update)
    current = _settings_for(context, user_id)
    summary = await auth.connection_summary(user_id)
    if summary is None:
        text = "Google Drive\n\nNot connected yet. Press Connect Google Drive."
    else:
        text = "Google Drive\n\nConnected account: " + (summary.get("email") or "authorized account") + "\n" \
            "Current folder: " + (current.folder_name or "not selected")
    await update.effective_message.reply_text(text, reply_markup=drive_menu(summary is not None))


async def folder_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await current_command(update, context)


async def current_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_owner(update, context):
        return
    _, _, auth, _, _ = _services(context)
    user_id = _user_id(update)
    if not await auth.is_connected(user_id):
        await update.effective_message.reply_text("Connect Google Drive first with /connect.")
        return
    current = _settings_for(context, user_id)
    if not current.folder_id:
        await update.effective_message.reply_text("No Drive folder is selected. Use /drive.")
        return
    await update.effective_message.reply_text(
        f"Current Drive folder\n\n{current.folder_name}\n"
        f"https://drive.google.com/drive/folders/{current.folder_id}",
        reply_markup=drive_menu(True),
    )


async def newfolder_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_owner(update, context):
        return
    current = _settings_for(context, _user_id(update))
    if not current.folder_id:
        await update.effective_message.reply_text("Select a current folder first with /drive.")
        return
    context.user_data["awaiting_create_folder"] = current.folder_id
    await update.effective_message.reply_text("Send the new folder name, or use /cancel.")


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_owner(update, context):
        return
    _, store, _, _, queue = _services(context)
    records = store.list_recent_uploads(_user_id(update), limit=10)
    lines = [f"Upload status\n\nActive: {queue.active_count}\nQueued: {queue.queued_count}\n"]
    if not records:
        lines.append("No uploads yet.")
    else:
        for record in records:
            lines.append(f"{record.status}: {record.filename} ({record.progress_percent}%)")
            if record.drive_web_view_link:
                lines.append(record.drive_web_view_link)
    await update.effective_message.reply_text("\n".join(lines))


async def files_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_owner(update, context):
        return
    settings, store, _, _, _ = _services(context)
    history = context.application.bot_data.get("upload_history")
    rows = history.records_for_user(_user_id(update)) if history is not None else []
    if not rows:
        await update.effective_message.reply_text("No uploaded files are recorded yet.")
        return

    report_path = settings.temp_directory / f"files_{_user_id(update)}.xlsx"
    try:
        build_files_xlsx(rows, report_path)
        with report_path.open("rb") as handle:
            await update.effective_message.reply_document(
                document=handle,
                filename="files.xlsx",
                caption=f"Your latest {len(rows)} upload record(s).",
            )
    finally:
        try:
            report_path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not remove report file %s", report_path, exc_info=True)


async def settings_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_owner(update, context):
        return
    current = _settings_for(context, _user_id(update))
    await update.effective_message.reply_text(
        "Settings\n\nChoose a setting to cycle through its values.",
        reply_markup=settings_menu(current.duplicate_mode, current.organization_mode, current.auto_create_folders),
    )


async def disconnect_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_owner(update, context):
        return
    _, _, auth, _, _ = _services(context)
    await auth.disconnect(_user_id(update))
    await update.effective_message.reply_text("Google Drive disconnected for this Telegram account.")


async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("awaiting_folder_link", None)
    context.user_data.pop("awaiting_create_folder", None)
    await update.effective_message.reply_text("Cancelled.")


async def text_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_owner(update, context):
        return
    text = (update.effective_message.text or "").strip()
    if context.user_data.pop("awaiting_folder_link", False):
        await set_folder_from_link(update, context, text)
        return
    if "awaiting_create_folder" in context.user_data:
        parent_id = context.user_data.pop("awaiting_create_folder")
        _, _, _, drive_service, _ = _services(context)
        try:
            folder = await drive_service.create_folder(_user_id(update), text, parent_id)
            await update.effective_message.reply_text(f"Folder created: {folder.get('name')}\nUse /drive to select it.")
        except Exception as exc:
            await update.effective_message.reply_text(f"Could not create folder: {exc}")
        return
    if FOLDER_LINK_RE.search(text):
        await set_folder_from_link(update, context, text)
        return
    await update.effective_message.reply_text("Send a file, a folder link, or use /help.")


async def set_folder_from_link(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    _, store, _, drive_service, _ = _services(context)
    match = FOLDER_LINK_RE.search(text)
    if not match:
        await update.effective_message.reply_text("That does not look like a Google Drive folder link.")
        return
    try:
        folder = await drive_service.get_folder(_user_id(update), match.group(1))
        store.update_drive_settings(_user_id(update), folder_id=folder["id"], folder_name=folder.get("name"))
        await update.effective_message.reply_text(
            f"Drive folder selected: {folder.get('name')}\nFuture uploads will go there.",
            reply_markup=drive_menu(True),
        )
    except DriveApiError as exc:
        await update.effective_message.reply_text(f"Could not use that folder: {exc}")


async def callback_query(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_owner(update, context):
        return
    query = update.callback_query
    await query.answer()
    data = query.data or ""
    user_id = _user_id(update)
    _, store, auth, drive_service, _ = _services(context)
    if data == "noop":
        return
    if data == "menu":
        await query.edit_message_text("Google Drive Upload Bot", reply_markup=main_menu())
        return
    if data == "status":
        await query.edit_message_text("Use /status to see your upload history.")
        return
    if data == "settings":
        await _show_settings(query, context, user_id)
        return
    if data == "drive:menu":
        await query.edit_message_text("Google Drive", reply_markup=drive_menu(await auth.is_connected(user_id)))
        return
    if data == "drive:connect":
        await query.edit_message_text("Open this Google authorization link:\n\n" + await auth.build_authorization_url(user_id), disable_web_page_preview=True)
        return
    if data == "drive:link":
        context.user_data["awaiting_folder_link"] = True
        await query.edit_message_text("Send a Google Drive folder link, or use /cancel.")
        return
    if data == "drive:current":
        current = _settings_for(context, user_id)
        await query.edit_message_text("Current folder: " + (current.folder_name or "not selected"), reply_markup=drive_menu(True))
        return
    if data.startswith("drive:browse:"):
        parts = data.split(":", 3)
        parent_id = parts[2]
        token = parts[3] if len(parts) > 3 else None
        try:
            folders, next_token = await drive_service.list_folders(user_id, parent_id, token)
            await query.edit_message_text("Choose a folder:", reply_markup=folder_list(folders, parent_id, next_token))
        except Exception as exc:
            await query.edit_message_text(f"Could not browse folders: {exc}", reply_markup=drive_menu(True))
        return
    if data.startswith("drive:select:"):
        try:
            folder = await drive_service.get_folder(user_id, data.split(":", 2)[2])
            store.update_drive_settings(user_id, folder_id=folder["id"], folder_name=folder.get("name"))
            await query.edit_message_text(f"Current folder set to: {folder.get('name')}", reply_markup=drive_menu(True))
        except Exception as exc:
            await query.edit_message_text(f"Could not select that folder: {exc}")
        return
    if data.startswith("drive:create"):
        parts = data.split(":", 2)
        context.user_data["awaiting_create_folder"] = parts[2] if len(parts) > 2 else "root"
        await query.edit_message_text("Send the new folder name, or use /cancel.")
        return
    if data == "drive:disconnect":
        await auth.disconnect(user_id)
        await query.edit_message_text("Google Drive disconnected.", reply_markup=drive_menu(False))
        return
    if data.startswith("settings:"):
        await _cycle_setting(query, context, user_id, data.split(":", 1)[1])


async def _show_settings(query, context, user_id: int) -> None:
    current = _settings_for(context, user_id)
    await query.edit_message_text("Settings", reply_markup=settings_menu(current.duplicate_mode, current.organization_mode, current.auto_create_folders))


async def _cycle_setting(query, context, user_id: int, setting: str) -> None:
    store = _services(context)[1]
    current = _settings_for(context, user_id)
    if setting == "duplicate":
        values = ["rename", "replace", "allow"]
        store.update_drive_settings(user_id, duplicate_mode=values[(values.index(current.duplicate_mode) + 1) % len(values)])
    elif setting == "organization":
        values = ["none", "type", "date"]
        store.update_drive_settings(user_id, organization_mode=values[(values.index(current.organization_mode) + 1) % len(values)])
    elif setting == "auto":
        store.update_drive_settings(user_id, auto_create_folders=not current.auto_create_folders)
    await _show_settings(query, context, user_id)

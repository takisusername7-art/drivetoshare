from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("📤 Upload File", callback_data="noop")],
            [InlineKeyboardButton("📁 Select Folder", callback_data="drive:browse:root")],
            [InlineKeyboardButton("🔗 Folder Link", callback_data="drive:link")],
            [InlineKeyboardButton("📍 Current Folder", callback_data="drive:current")],
            [InlineKeyboardButton("📊 Upload Status", callback_data="status")],
            [InlineKeyboardButton("⚙️ Settings", callback_data="settings")],
        ]
    )


def drive_menu(connected: bool) -> InlineKeyboardMarkup:
    if not connected:
        return InlineKeyboardMarkup([[InlineKeyboardButton("🔗 Connect Google Drive", callback_data="drive:connect")]])
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("📂 Change Folder", callback_data="drive:browse:root")],
            [InlineKeyboardButton("➕ Create Folder", callback_data="drive:create")],
            [InlineKeyboardButton("🔗 Set Folder Link", callback_data="drive:link")],
            [InlineKeyboardButton("📍 Current Folder", callback_data="drive:current")],
            [InlineKeyboardButton("🔄 Reconnect", callback_data="drive:connect")],
            [InlineKeyboardButton("❌ Disconnect", callback_data="drive:disconnect")],
        ]
    )


def folder_list(folders: list[dict], parent_id: str, next_page_token: str | None = None) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(f"📁 {folder['name'][:50]}", callback_data=f"drive:select:{folder['id']}")]
        for folder in folders
    ]
    rows.append([InlineKeyboardButton("➕ Create Folder Here", callback_data=f"drive:create:{parent_id}")])
    if next_page_token:
        rows.append([InlineKeyboardButton("➡️ Next Page", callback_data=f"drive:browse:{parent_id}:{next_page_token}")])
    rows.append([InlineKeyboardButton("⬅️ Drive Menu", callback_data="drive:menu")])
    return InlineKeyboardMarkup(rows)


def settings_menu(duplicate_mode: str, organization_mode: str, auto_create: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(f"Duplicate: {duplicate_mode}", callback_data="settings:duplicate")],
            [InlineKeyboardButton(f"Organization: {organization_mode}", callback_data="settings:organization")],
            [InlineKeyboardButton(f"Auto folders: {'on' if auto_create else 'off'}", callback_data="settings:auto")],
            [InlineKeyboardButton("⬅️ Main Menu", callback_data="menu")],
        ]
    )

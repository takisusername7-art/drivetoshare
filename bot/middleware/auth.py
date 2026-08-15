from telegram import Update
from telegram.ext import ContextTypes


def user_id_from_update(update: Update) -> int | None:
    return update.effective_user.id if update.effective_user else None


def is_private_chat(update: Update) -> bool:
    chat = update.effective_chat
    return bool(chat and chat.type == "private")


async def require_owner(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Compatibility name retained for handlers; any user may use private chats."""
    if not is_private_chat(update):
        if update.callback_query:
            await update.callback_query.answer("Please use this bot in a private chat.", show_alert=True)
        elif update.effective_message:
            await update.effective_message.reply_text("Please message me privately; group chats are not supported.")
        return False
    return update.effective_user is not None

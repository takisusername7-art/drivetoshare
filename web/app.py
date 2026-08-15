from __future__ import annotations

import html
import logging

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from telegram import Update
from telegram.ext import Application

from config import Settings
from google_drive.auth import GoogleAuthService

logger = logging.getLogger(__name__)


def create_web_app(settings: Settings, auth: GoogleAuthService, telegram_application: Application) -> FastAPI:
    app = FastAPI(title=settings.application_name, docs_url=None, redoc_url=None)

    @app.get("/health", response_class=JSONResponse)
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/auth/google", response_class=RedirectResponse)
    async def auth_start(user_id: int) -> RedirectResponse:
        return RedirectResponse(await auth.build_authorization_url(user_id), status_code=302)

    @app.get("/auth/google/callback", response_class=HTMLResponse)
    async def auth_callback(code: str | None = None, state: str | None = None, error: str | None = None) -> HTMLResponse:
        if error:
            return HTMLResponse(
                f"<h1>Google authorization was not completed</h1><p>{html.escape(error)}</p>",
                status_code=400,
            )
        if not code or not state:
            return HTMLResponse("<h1>Missing OAuth code or state</h1>", status_code=400)
        try:
            result = await auth.complete_authorization(state, code)
            await telegram_application.bot.send_message(
                chat_id=result.telegram_user_id,
                text=(
                    "✅ Google Drive connected successfully.\n"
                    f"Account: {result.google_email or 'authorized account'}\n\n"
                    "Use /drive to select the upload folder."
                ),
            )
            return HTMLResponse(
                "<h1>Google Drive connected</h1><p>You can return to Telegram and select an upload folder with /drive.</p>"
            )
        except Exception as exc:
            logger.exception("Google OAuth callback failed")
            return HTMLResponse(
                f"<h1>Google authorization failed</h1><p>{html.escape(str(exc))}</p>",
                status_code=400,
            )

    @app.post("/telegram/webhook")
    async def telegram_webhook(request: Request, x_telegram_bot_api_secret_token: str | None = Header(default=None)) -> JSONResponse:
        if settings.webhook_secret and x_telegram_bot_api_secret_token != settings.webhook_secret:
            raise HTTPException(status_code=403, detail="Invalid webhook secret")
        payload = await request.json()
        update = Update.de_json(payload, telegram_application.bot)
        await telegram_application.process_update(update)
        return JSONResponse({"ok": True})

    return app

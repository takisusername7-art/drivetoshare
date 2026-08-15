# Telegram Drive Bot — Local Bot API version

This project is a public multi-user Telegram bot that uploads each user’s Telegram files and videos to that user’s own Google Drive account. It uses Telegram’s official Local Bot API Server in the same Docker container as the Python bot. Users do **not** log in with their Telegram phone number, OTP, or 2FA password.

## Why this version is different

The normal cloud Bot API has cloud file-transfer restrictions. Telegram’s official Local Bot API Server, when run with `--local`, supports downloading files without a size limit and uploading files up to 2000 MB. It also returns local file paths from `getFile`, which lets the Python bot upload directly from the same container.

The local server requires the bot owner’s Telegram `api_id` and `api_hash`, but those credentials are used only by the server. They are never requested from users. See the official [Telegram Bot API Server repository](https://github.com/tdlib/telegram-bot-api) and [Bot API documentation](https://core.telegram.org/bots/api).

## Important deployment rules

Use one Render web service and keep `Root Directory` blank because `Dockerfile` and `render.yaml` are in the repository root. Do not enter `.yaml`, `render.yaml`, or a file name in the Root Directory field.

The container runs two processes: the official Local Bot API Server on private port `8081`, and the Python bot plus FastAPI health/OAuth server on Render port `10000`. Only port `10000` is exposed publicly. The local API endpoint must remain `http://127.0.0.1:8081`.

Because the project intentionally has no database or persistent volume, in-memory Google sessions and upload history disappear after a Render restart. Users must authorize Google Drive again after a restart. Temporary files are deleted after upload.

## Render migration steps

1. Stop or disable the old Cloud Bot API service before moving the bot to this project. Telegram’s official migration instructions say that a bot should be deregistered from the cloud server before using a local server.
2. Upload the **complete contents** of this project to the GitHub repository root. Replace the old Cloud API project; do not upload only one or two files.
3. In Render, use Docker deployment with `Root Directory` blank. Commit the changes and choose **Manual Deploy → Deploy latest commit** if auto-deploy does not start.
4. Add the environment variables listed below. Do not paste any secret into GitHub or into a chat.
5. Wait until the service is Live and the health check succeeds at `https://YOUR-RENDER-SERVICE.onrender.com/health`.

The application calls the cloud Bot API `logOut` method once during startup so the bot can be moved cleanly to the local server. Do not run two copies of the same bot at the same time, because Telegram does not guarantee that both instances receive all updates.

## Render environment variables

Required values are:

```text
TELEGRAM_BOT_TOKEN=<new BotFather token>
TELEGRAM_API_ID=<your Telegram API ID>
TELEGRAM_API_HASH=<your Telegram API hash>
TELEGRAM_API_BASE_URL=http://127.0.0.1:8081
LOCAL_BOT_API=true
LOCAL_BOT_API_BINARY=/usr/local/bin/telegram-bot-api
LOCAL_BOT_API_PORT=8081
LOCAL_BOT_API_DATA_DIRECTORY=/tmp/telegram-bot-api-data
LOCAL_BOT_API_TEMP_DIRECTORY=/tmp/telegram-bot-api-temp
GOOGLE_CLIENT_ID=<Google OAuth web client ID>
GOOGLE_CLIENT_SECRET=<Google OAuth web client secret>
GOOGLE_REDIRECT_URI=https://YOUR-RENDER-SERVICE.onrender.com/auth/google/callback
UPDATE_MODE=polling
TEMP_DIRECTORY=/tmp/telegram-drive-bot
PORT=10000
```

Recommended optional values are:

```text
MAX_CONCURRENT_UPLOADS=1
UPLOAD_CHUNK_SIZE=8388608
DUPLICATE_MODE=rename
AUTO_CREATE_FOLDERS=false
ORGANIZATION_MODE=none
OAUTH_STATE_TTL_SECONDS=900
APPLICATION_NAME=Telegram Drive Bot
LOG_LEVEL=INFO
WEB_HOST=0.0.0.0
```

The `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` are the same values obtained from Telegram’s developer page. They are not the bot token and are not entered by end users.

## Google OAuth callback

For a Render service at `https://rtx5060.onrender.com`, set this exact value in Render:

```text
GOOGLE_REDIRECT_URI=https://rtx5060.onrender.com/auth/google/callback
```

Add the exact same URL under the Google OAuth Web Application client’s **Authorized redirect URIs**. Authorized JavaScript origins may remain blank because the OAuth exchange is server-side. The Google OAuth consent screen must include the Google accounts that are being tested.

## User flow

A user sends `/start`, then `/connect` to authorize their own Google Drive account. The user uses `/drive` to choose a destination folder. After that, the user sends a document or video in the private chat with the bot. The bot receives the update through the Local Bot API, downloads the media into temporary container storage, uploads it to that user’s selected Drive folder, sends the Drive link, and deletes the temporary file.

No Telegram channel is required. No Telegram phone login is required. No OTP or 2FA password should ever be requested from an end user.

## Security

Regenerate the Telegram bot token in BotFather if the old token appeared in logs or chat. Store the new token only in Render Environment. Treat the Telegram API hash, Google client secret, and bot token as private credentials.

## References

1. [Telegram Bot API Server — official repository](https://github.com/tdlib/telegram-bot-api)
2. [Telegram Bot API — official documentation](https://core.telegram.org/bots/api)
3. [Telegram Bot API Server build instructions](https://tdlib.github.io/telegram-bot-api/build.html)

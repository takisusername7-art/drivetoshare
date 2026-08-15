from datetime import datetime
from pathlib import Path

import pytest
from telegram import Chat, Document, Message, PhotoSize, User as TelegramUser

from bot.handlers.commands import FOLDER_LINK_RE
from config import Settings
from services.memory_store import InMemoryStore, UploadStatus
from services.telegram_service import TelegramFileService


def test_in_memory_user_and_upload_state() -> None:
    store = InMemoryStore()
    settings = store.get_or_create_drive_settings(123, {"duplicate_mode": "rename", "organization_mode": "none"})
    settings.folder_id = "folder-id"
    settings.folder_name = "Folder"
    record = store.create_upload(
        telegram_user_id=123,
        telegram_chat_id=123,
        telegram_message_id=5,
        telegram_file_id="file-id",
        filename="example.bin",
        mime_type="application/octet-stream",
        size_bytes=100,
        target_folder_id=settings.folder_id,
        target_folder_name=settings.folder_name,
    )
    assert record.status == UploadStatus.QUEUED
    assert store.list_recent_uploads(123)[0].filename == "example.bin"
    store.update_upload(record.id, status=UploadStatus.COMPLETE, progress_percent=100)
    assert store.get_upload(record.id).status == UploadStatus.COMPLETE


def test_oauth_state_is_ephemeral_and_keeps_pkce_verifier() -> None:
    store = InMemoryStore()
    state = store.create_oauth_state("state", 123, 900, code_verifier="pkce-verifier")
    consumed = store.consume_oauth_state("state")
    assert consumed.telegram_user_id == 123
    assert consumed.code_verifier == "pkce-verifier"
    assert store.consume_oauth_state("state") is None
    assert state.state == "state"


def test_folder_link_parser() -> None:
    assert FOLDER_LINK_RE.search("https://drive.google.com/drive/folders/abc_123-xyz").group(1) == "abc_123-xyz"
    assert FOLDER_LINK_RE.search("https://drive.google.com/drive/u/0/folders/abc")
    assert not FOLDER_LINK_RE.search("https://drive.google.com/file/d/abc/view")


def test_telegram_file_extraction_for_multiple_media_types() -> None:
    service = TelegramFileService()
    user = TelegramUser(id=123, first_name="User", is_bot=False)
    document = Document(file_id="doc-id", file_unique_id="doc-unique", file_name="archive.zip", mime_type="application/zip", file_size=12)
    message = Message(message_id=1, date=datetime.now(), chat=Chat(id=123, type="private"), document=document, from_user=user)
    info = service.extract_file(message)
    assert info is not None
    assert info.filename == "archive.zip"
    assert info.mime_type == "application/zip"

    photo = PhotoSize(file_id="photo-id", file_unique_id="photo-unique", width=100, height=100, file_size=10)
    photo_message = Message(message_id=2, date=datetime.now(), chat=Chat(id=123, type="private"), photo=[photo], from_user=user)
    photo_info = service.extract_file(photo_message)
    assert photo_info is not None
    assert photo_info.filename == "photo_photo-unique.jpg"
    assert photo_info.mime_type == "image/jpeg"


async def test_local_api_absolute_file_is_moved(tmp_path: Path) -> None:
    source = tmp_path / "local-api-source.bin"
    destination = tmp_path / "staging" / "upload.bin"
    source.write_bytes(b"large-file-placeholder")

    class FakeFile:
        file_path = str(source)

        async def download_to_drive(self, **kwargs):
            raise AssertionError("local absolute path should not be downloaded a second time")

    class FakeBot:
        async def get_file(self, file_id: str) -> FakeFile:
            assert file_id == "file-id"
            return FakeFile()

    info = TelegramFileService().extract_file(
        Message(
            message_id=3,
            date=datetime.now(),
            chat=Chat(id=123, type="private"),
            document=Document(
                file_id="file-id",
                file_unique_id="file-unique",
                file_name="upload.bin",
                mime_type="application/octet-stream",
                file_size=21,
            ),
        )
    )
    assert info is not None
    result = await TelegramFileService().download(FakeBot(), info, destination)
    assert result == destination
    assert destination.read_bytes() == b"large-file-placeholder"
    assert not source.exists()


def test_settings_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "bot-token")
    monkeypatch.setenv("TELEGRAM_API_ID", "30381557")
    monkeypatch.setenv("TELEGRAM_API_HASH", "api-hash")
    monkeypatch.setenv("TELEGRAM_API_BASE_URL", "http://127.0.0.1:8081")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "https://example.com/auth/google/callback")
    monkeypatch.setenv("TEMP_DIRECTORY", str(tmp_path / "temp"))
    monkeypatch.setenv("AUTO_CREATE_FOLDERS", "true")
    loaded = Settings.from_env()
    assert loaded.owner_telegram_id is None
    assert loaded.telegram_api_id == 30381557
    assert loaded.telegram_api_hash == "api-hash"
    assert loaded.local_bot_api is True
    assert loaded.telegram_api_base_url == "http://127.0.0.1:8081"
    assert loaded.auto_create_folders is True
    assert loaded.duplicate_mode == "rename"

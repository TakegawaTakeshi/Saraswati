"""Optional Google Drive API v3 client for Saraswati."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

BASE_DIR = Path(__file__).resolve().parent
CREDS_FILE = BASE_DIR / "credentials.json"
TOKEN_FILE = BASE_DIR / "token.json"
SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]


def is_configured() -> bool:
    return TOKEN_FILE.exists()


def _get_service():
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        else:
            raise RuntimeError("Run `python gdrive.py` once to authorize Google Drive.")
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def list_drive_books(exts: set[str]) -> list[dict[str, Any]]:
    service = _get_service()
    q = (
        "trashed = false and ("
        "name contains '.pdf' or name contains '.epub' or "
        "name contains '.txt' or name contains '.azw3' or name contains '.djvu')"
    )
    items: list[dict[str, Any]] = []
    page_token = None
    while True:
        resp = (
            service.files()
            .list(
                q=q,
                spaces="drive",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
                fields="nextPageToken, files(id, name, mimeType, shortcutDetails)",
                pageSize=200,
                pageToken=page_token,
            )
            .execute()
        )
        for f in resp.get("files", []):
            if Path(f["name"]).suffix.lower() in exts:
                file_id = f["id"]
                if f.get("mimeType") == "application/vnd.google-apps.shortcut":
                    file_id = f.get("shortcutDetails", {}).get("targetId", file_id)
                items.append({"id": file_id, "name": f["name"]})
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return items


def download_file(file_id: str, dest: Path) -> None:
    service = _get_service()
    request = service.files().get_media(fileId=file_id, supportsAllDrives=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with tmp.open("wb") as fh:
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
    tmp.replace(dest)


if __name__ == "__main__":
    if not CREDS_FILE.exists():
        raise SystemExit(f"Place your OAuth credentials file at: {CREDS_FILE}")
    flow = InstalledAppFlow.from_client_secrets_file(str(CREDS_FILE), SCOPES)
    creds = flow.run_local_server(port=8080, open_browser=False)
    TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    print(f"Authorized! Token saved to {TOKEN_FILE}")

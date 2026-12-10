"""OAuth token in the keyring and the few Gmail API calls the alerts need."""

import base64
import contextlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parseaddr
from pathlib import Path

import httpx
import keyring
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
KEYRING_SERVICE = "job-buddy"
KEYRING_USER = "gmail-token"
API = "https://gmail.googleapis.com/gmail/v1/users/me"


class NotConnected(Exception):
    """No Gmail token yet: run `uv run python -m app.gmail login`."""


@dataclass
class Message:
    id: str
    received_at: datetime
    sender: str
    subject: str
    text: str
    html: str


def save_token(credentials: Credentials) -> None:
    keyring.set_password(KEYRING_SERVICE, KEYRING_USER, credentials.to_json())


def delete_token() -> None:
    with contextlib.suppress(keyring.errors.PasswordDeleteError):
        keyring.delete_password(KEYRING_SERVICE, KEYRING_USER)


def is_connected() -> bool:
    try:
        return keyring.get_password(KEYRING_SERVICE, KEYRING_USER) is not None
    except keyring.errors.KeyringError:
        return False


def load_credentials() -> Credentials:
    stored = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
    if not stored:
        raise NotConnected("Gmail não conectado: rode `uv run python -m app.gmail login`")
    credentials = Credentials.from_authorized_user_info(json.loads(stored), SCOPES)
    if not credentials.valid:
        if not credentials.refresh_token:
            raise NotConnected("Login do Gmail expirou: rode `uv run python -m app.gmail login`")
        credentials.refresh(Request())
        save_token(credentials)
    return credentials


def login(client_secrets: Path) -> None:
    """Opens Google's sign-in page in the browser and keeps the token in the keyring."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(str(client_secrets), SCOPES)
    credentials = flow.run_local_server(host="127.0.0.1", port=0, open_browser=True)
    save_token(credentials)


def _decode(data: str) -> str:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")


def _bodies(part: dict, found: dict[str, str]) -> None:
    mime = part.get("mimeType", "")
    data = part.get("body", {}).get("data")
    if data and mime in ("text/plain", "text/html") and mime not in found:
        found[mime] = _decode(data)
    for child in part.get("parts") or []:
        _bodies(child, found)


def to_message(raw: dict) -> Message:
    headers = {h["name"].lower(): h["value"] for h in raw["payload"].get("headers", [])}
    bodies: dict[str, str] = {}
    _bodies(raw["payload"], bodies)
    return Message(
        id=raw["id"],
        received_at=datetime.fromtimestamp(int(raw["internalDate"]) / 1000, UTC),
        sender=parseaddr(headers.get("from", ""))[1].lower(),
        subject=headers.get("subject", ""),
        text=bodies.get("text/plain", ""),
        html=bodies.get("text/html", ""),
    )


class GmailClient:
    def __init__(self, credentials: Credentials, client: httpx.Client | None = None):
        self._credentials = credentials
        self._client = client or httpx.Client(timeout=30)

    def _get(self, path: str, params: dict | None = None) -> dict:
        if not self._credentials.valid:
            self._credentials.refresh(Request())
            save_token(self._credentials)
        response = self._client.get(
            f"{API}/{path}",
            params=params,
            headers={"Authorization": f"Bearer {self._credentials.token}"},
        )
        response.raise_for_status()
        return response.json()

    def search(self, query: str, limit: int = 200) -> list[str]:
        """Message ids matching a Gmail search, newest first."""
        ids: list[str] = []
        token = None
        while len(ids) < limit:
            params = {"q": query, "maxResults": min(100, limit - len(ids))}
            if token:
                params["pageToken"] = token
            page = self._get("messages", params)
            ids += [m["id"] for m in page.get("messages", [])]
            token = page.get("nextPageToken")
            if not token:
                break
        return ids

    def message(self, message_id: str) -> Message:
        return to_message(self._get(f"messages/{message_id}", {"format": "full"}))

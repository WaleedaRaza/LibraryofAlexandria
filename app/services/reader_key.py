"""A reader's own model key: connected through OpenRouter, encrypted by Cloud KMS, used only for them.

- The key arrives by OpenRouter's PKCE flow, so nobody pastes or sees it.
- Only KMS ciphertext is stored, bound to the reader's id: a row copied to another account will not decrypt.
- The plain key exists in memory for the length of one request. It is never logged and never sent back out.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from base64 import b64decode, b64encode, urlsafe_b64encode
from urllib.parse import urlencode

import httpx

from ..config import settings
from ..db.database import get_db, get_supabase, is_sqlite_mode

AUTH_URL = "https://openrouter.ai/auth"
EXCHANGE_URL = "https://openrouter.ai/api/v1/auth/keys"
BASE_URL = "https://openrouter.ai/api/v1"
STATE_SECONDS = 600


class ReaderKeyError(ValueError):
    """A reason the key cannot be connected or used, phrased for the reader."""


def available() -> bool:
    return bool(settings.OWN_KEY_ENABLED and settings.KMS_KEY_NAME)


# ---- encryption ---------------------------------------------------------------------------
def _kms(action: str, body: dict) -> dict:
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloudkms"])
    response = AuthorizedSession(credentials).post(
        f"https://cloudkms.googleapis.com/v1/{settings.KMS_KEY_NAME}:{action}", json=body, timeout=10)
    response.raise_for_status()
    return response.json()


def _bound_to(user_id: str) -> str:
    return b64encode(f"libxndr-reader-key:{user_id}".encode()).decode()


def encrypt(user_id: str, key: str) -> str:
    return _kms("encrypt", {"plaintext": b64encode(key.encode()).decode(),
                            "additionalAuthenticatedData": _bound_to(user_id)})["ciphertext"]


def decrypt(user_id: str, ciphertext: str) -> str:
    return b64decode(_kms("decrypt", {"ciphertext": ciphertext,
                                      "additionalAuthenticatedData": _bound_to(user_id)})["plaintext"]).decode()


# ---- connecting ---------------------------------------------------------------------------
# Firebase Hosting forwards only the session cookie, so the verifier is derived instead of stored:
# the state carries a random nonce and an expiry, signed for this one reader.
def _mac(*parts: str) -> bytes:
    return hmac.new(settings.SECRET_KEY.encode(), "|".join(parts).encode(), hashlib.sha256).digest()


def _b64(value: bytes) -> str:
    return urlsafe_b64encode(value).rstrip(b"=").decode()


def _verifier(user_id: str, nonce: str) -> str:
    return _b64(_mac("openrouter-verifier", user_id, nonce))


def connect_url(user_id: str, callback_url: str) -> str:
    nonce, expires = secrets.token_urlsafe(24), str(int(time.time()) + STATE_SECONDS)
    state = f"{nonce}.{expires}.{_b64(_mac('openrouter-state', user_id, nonce, expires))}"
    challenge = _b64(hashlib.sha256(_verifier(user_id, nonce).encode()).digest())
    return f"{AUTH_URL}?" + urlencode({"callback_url": callback_url, "code_challenge": challenge,
                                       "code_challenge_method": "S256", "state": state, "key_label": "LibXNDR"})


def finish(user_id: str, code: str, state: str) -> None:
    nonce, _, rest = state.partition(".")
    expires, _, signature = rest.partition(".")
    good = hmac.compare_digest(signature.encode(), _b64(_mac("openrouter-state", user_id, nonce, expires)).encode())
    if not code or not good or int(expires) < time.time():
        raise ReaderKeyError("That connection expired or was cancelled. Nothing was saved. Try again.")
    try:
        response = httpx.post(EXCHANGE_URL, timeout=15, json={
            "code": code, "code_verifier": _verifier(user_id, nonce), "code_challenge_method": "S256"})
        key = response.json().get("key") if response.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        key = None
    if not key:
        raise ReaderKeyError("OpenRouter did not hand over a key. Nothing was saved. Try again.")
    _save(user_id, encrypt(user_id, key), key[-4:])


# ---- storage ------------------------------------------------------------------------------
def _save(user_id: str, ciphertext: str, last_four: str) -> None:
    record = {"user_id": user_id, "provider": "openrouter", "ciphertext": ciphertext, "last_four": last_four}
    if is_sqlite_mode():
        db = get_db()
        with db:
            db.execute("INSERT OR REPLACE INTO user_llm_credential(user_id, provider, ciphertext, last_four) "
                       "VALUES(:user_id,:provider,:ciphertext,:last_four)", record)
    else:
        get_supabase().table("user_llm_credential").upsert(record, on_conflict="user_id").execute()


def _row(user_id: str) -> dict | None:
    if is_sqlite_mode():
        row = get_db().execute("SELECT * FROM user_llm_credential WHERE user_id = ?", (user_id,)).fetchone()
        return dict(row) if row else None
    rows = get_supabase().table("user_llm_credential").select("*").eq("user_id", user_id).limit(1).execute().data
    return rows[0] if rows else None


def last_four(user_id: str) -> str | None:
    row = _row(user_id) if available() else None
    return row["last_four"] if row else None


def remove(user_id: str) -> None:
    if is_sqlite_mode():
        db = get_db()
        with db:
            db.execute("DELETE FROM user_llm_credential WHERE user_id = ?", (user_id,))
    else:
        get_supabase().table("user_llm_credential").delete().eq("user_id", user_id).execute()


def provider_for(user_id: str):
    """A model client on the reader's own key, or None when they have not connected one."""
    row = _row(user_id) if available() else None
    if not row:
        return None
    from ..agents.llm_provider import LLMProvider

    return LLMProvider(api_key=decrypt(user_id, row["ciphertext"]), model=settings.OPENROUTER_MODEL,
                       base_url=BASE_URL, max_retries=2, timeout=45)

"""Minimal Plaid REST client — Sandbox environment only.

FinPilot never talks to Plaid's Development/Production environments, so only fake Sandbox
institutions and test credentials (user_good / pass_good) can ever be linked.
Request and response bodies are never logged: they contain access tokens and account data.
"""
from __future__ import annotations

import base64
import hashlib

import httpx
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_jwt_secret, get_settings

SANDBOX_URL = "https://sandbox.plaid.com"
TEST_CREDENTIALS = {"username": "user_good", "password": "pass_good"}


class PlaidError(Exception):
    def __init__(self, code: str, message: str, status: int = 502):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def enabled() -> bool:
    s = get_settings()
    return bool(s.plaid_client_id and s.plaid_secret and s.plaid_env.lower() == "sandbox")


def call(path: str, body: dict) -> dict:
    if not enabled():
        raise PlaidError("NOT_CONFIGURED", "Plaid Sandbox isn't configured on this server.", 503)
    s = get_settings()
    payload = {"client_id": s.plaid_client_id, "secret": s.plaid_secret, **body}
    try:
        r = httpx.post(f"{SANDBOX_URL}{path}", json=payload, timeout=30)
    except httpx.HTTPError:
        raise PlaidError("NETWORK", "Couldn't reach Plaid. Check your internet connection and try again.") from None
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code >= 400:
        raise PlaidError(data.get("error_code", "PLAID_ERROR"),
                         data.get("display_message") or data.get("error_message") or "Plaid returned an error.")
    return data


# ---- access-token encryption at rest

def _fernet() -> Fernet:
    key = hashlib.sha256(b"finpilot-plaid-token:" + get_jwt_secret().encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_token(token: str) -> str:
    return _fernet().encrypt(token.encode()).decode()


def decrypt_token(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        raise PlaidError("TOKEN_UNREADABLE", "This Plaid connection can't be used anymore (the server secret "
                         "changed). Unlink it and connect again.", 409) from None

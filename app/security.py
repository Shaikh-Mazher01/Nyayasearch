"""Admin protection for /ingest and /metrics: send the header  X-API-Key: <ADMIN_API_KEY>.
Placeholder and short keys are refused, so copying .env.example never yields a working key."""
import hmac

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader

_header = APIKeyHeader(name="X-API-Key", auto_error=False)
MIN_KEY_LEN = 16
PLACEHOLDERS = ("change_me", "changeme", "your_", "secret", "password", "admin", "example", "test")


def key_is_acceptable(key: str) -> bool:
    low = (key or "").lower()
    return len(low) >= MIN_KEY_LEN and not any(p in low for p in PLACEHOLDERS)


async def require_admin(request: Request, key: str | None = Depends(_header)) -> None:
    expected = request.app.state.services.settings.admin_api_key
    if not expected:
        raise HTTPException(403, "Admin routes are locked: set ADMIN_API_KEY in .env")
    if not key_is_acceptable(expected):
        raise HTTPException(403, "Admin routes are locked: ADMIN_API_KEY is a placeholder or shorter than 16 characters")
    if not key or not hmac.compare_digest(key.encode(), expected.encode()):        # constant-time compare
        raise HTTPException(401, "Invalid or missing X-API-Key")


async def require_api_key(request: Request, key: str | None = Depends(_header)) -> None:
    """Optional protection for /v1 research routes: active only when API_KEYS is configured (comma separated)."""
    allowed = [k for k in request.app.state.services.settings.api_keys.split(",") if k.strip()]
    if not allowed:
        return
    if not key or not any(hmac.compare_digest(key.encode(), a.strip().encode()) for a in allowed):
        raise HTTPException(401, "Invalid or missing X-API-Key")

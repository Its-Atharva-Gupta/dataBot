"""Per-visitor rate limits (slowapi). A visitor is their IP address; behind your own reverse proxy,
set TRUST_PROXY=true so the address comes from X-Forwarded-For."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded

from app.config import get_settings

UPLOAD = "10/minute"
DASHBOARD = "120/minute"
PLAN = "10/minute"
ASK = "10/minute"
SUMMARY = "12/minute"  # refreshes after filter changes; the daily AI cap guards cost


def visitor_id(request: Request) -> str:
    if get_settings().trust_proxy:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


limiter = Limiter(key_func=visitor_id, headers_enabled=False)


async def rate_limited_handler(_: Request, exc: RateLimitExceeded) -> JSONResponse:
    return JSONResponse(status_code=429, content={
        "code": "rate_limited",
        "message": "That's a lot of requests in a short time. Wait a minute, then try again.",
    })

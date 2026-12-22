"""HTTP middleware (runs around every request).

 RequestContextMiddleware  - gives every request an id, times it, writes one access-log line
 RateLimitMiddleware       - max N requests per minute per client IP (in memory, fine for one instance)
 BodySizeLimitMiddleware   - rejects huge request bodies early
CORS is added in main.py with Starlette's built-in middleware.
"""
import logging
import time
import uuid
from collections import OrderedDict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from observability.logging import request_id_var

log = logging.getLogger("http")
OPEN_PATHS = ("/health", "/docs", "/openapi.json", "/redoc")


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        token = request_id_var.set(rid)
        request.state.request_id = rid
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        ms = round((time.perf_counter() - start) * 1000, 1)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Process-Time-ms"] = str(ms)
        record = log.makeRecord(log.name, logging.INFO, "", 0,
                                f"{request.method} {request.url.path} -> {response.status_code} in {ms} ms",
                                None, None)
        record.extra_fields = {"request_id": rid}
        log.handle(record)
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Sliding window per client. Memory is bounded (LRU of `max_clients` windows). With `trust_proxy_header`
    set (e.g. "x-forwarded-for") the client is the `trusted_proxy_hops`-th address from the RIGHT of that header (the one
    your own proxy appended). Enable it only behind a proxy you control; the left-most entries can be forged."""

    def __init__(self, app, per_minute: int = 30, max_clients: int = 10_000, trust_proxy_header: str = "",
                 trusted_proxy_hops: int = 1):
        super().__init__(app)
        self.per_minute, self.max_clients = per_minute, max_clients
        self.header = trust_proxy_header.lower().strip()
        self.hops = max(1, trusted_proxy_hops)
        self.hits: "OrderedDict[str, deque]" = OrderedDict()

    def client_id(self, request: Request) -> str:
        if self.header and request.headers.get(self.header):
            # Each proxy APPENDS the address it saw, so only the entries added by OUR proxies can be trusted. The client
            # is the Nth address from the right; anything the caller put further left is attacker-controlled.
            parts = [p.strip() for p in request.headers[self.header].split(",") if p.strip()]
            if len(parts) >= self.hops:
                return parts[-self.hops][:64]
        return request.client.host if request.client else "unknown"

    async def dispatch(self, request: Request, call_next):
        if request.url.path.startswith(OPEN_PATHS) or self.per_minute <= 0:
            return await call_next(request)
        ip, now = self.client_id(request), time.monotonic()
        window = self.hits.pop(ip, None) or deque()
        self.hits[ip] = window                                   # most recently used goes last
        while len(self.hits) > self.max_clients:
            self.hits.popitem(last=False)
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= self.per_minute:
            retry = int(60 - (now - window[0])) + 1
            return JSONResponse({"detail": "Too many requests. Please slow down."}, status_code=429,
                                headers={"Retry-After": str(retry)})
        window.append(now)
        return await call_next(request)


class BodySizeLimitMiddleware:
    """Pure ASGI: counts the bytes actually received, so chunked bodies without Content-Length cannot bypass the limit."""

    def __init__(self, app, max_bytes: int = 100_000, upload_max_bytes: int = 60_000_000):
        self.app, self.max_bytes, self.upload_max_bytes = app, max_bytes, upload_max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        limit = self.upload_max_bytes if path.startswith("/ingest") else self.max_bytes
        headers = dict(scope.get("headers") or [])
        length = headers.get(b"content-length", b"").decode()
        if length.isdigit() and int(length) > limit:
            return await self._reject(send)
        seen, started = 0, False

        async def counting_receive():
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    raise _TooLarge()
            return message

        async def tracking_send(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, counting_receive, tracking_send)
        except _TooLarge:
            if not started:
                await self._reject(send)

    @staticmethod
    async def _reject(send):
        body = b'{"detail":"Request body too large."}'
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


class _TooLarge(Exception):
    pass


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
               "Cache-Control": "no-store", "Permissions-Policy": "geolocation=(), camera=(), microphone=()"}

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        for k, v in self.HEADERS.items():
            response.headers.setdefault(k, v)
        return response

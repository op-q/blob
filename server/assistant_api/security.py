from __future__ import annotations

from dataclasses import dataclass, field
from ipaddress import ip_address
import os
import time
from collections.abc import Callable, Mapping
from urllib.parse import urlparse
from uuid import uuid4


DEFAULT_PUBLIC_PATHS = ("/health", "/v1/sessions")
DEFAULT_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}
NATIVE_APP_ORIGIN_SCHEMES = (
    "blob",
    "blob-mobile",
    "exp",
    "exp+blob-mobile",
    "file",
)


@dataclass(frozen=True)
class ApiSecuritySettings:
    rate_limit_per_minute: int = 120
    internal_header_required: bool = False
    internal_header_name: str = "x-blob-internal"
    internal_header_value: str = ""
    public_paths: tuple[str, ...] = DEFAULT_PUBLIC_PATHS
    allowed_origins: tuple[str, ...] = ("*",)

    @classmethod
    def from_environment(
        cls,
        env: Mapping[str, str] | None = None,
    ) -> "ApiSecuritySettings":
        values = env if env is not None else os.environ
        return cls(
            rate_limit_per_minute=env_int(
                values,
                "ASSISTANT_RATE_LIMIT_PER_MINUTE",
                120,
            ),
            internal_header_required=env_bool(
                values,
                "ASSISTANT_REQUIRE_INTERNAL_API_HEADER",
            ),
            internal_header_name=values.get(
                "ASSISTANT_INTERNAL_API_HEADER",
                "x-blob-internal",
            ).lower(),
            internal_header_value=values.get("ASSISTANT_INTERNAL_API_TOKEN", ""),
            allowed_origins=split_csv(values.get("ASSISTANT_ALLOWED_ORIGINS", "*")),
        )


@dataclass
class InMemoryRateLimiter:
    limit: int
    window_seconds: float = 60.0
    clock: Callable[[], float] = time.monotonic
    buckets: dict[str, list[float]] = field(default_factory=dict)

    def allow(self, key: str) -> bool:
        if self.limit <= 0:
            return True

        now = self.clock()
        cutoff = now - self.window_seconds
        bucket = [
            timestamp
            for timestamp in self.buckets.get(key, [])
            if timestamp > cutoff
        ]
        if len(bucket) >= self.limit:
            self.buckets[key] = bucket
            return False

        bucket.append(now)
        self.buckets[key] = bucket
        return True


def install_api_security(app: object, settings: ApiSecuritySettings | None = None) -> None:
    security_settings = settings or ApiSecuritySettings.from_environment()
    limiter = InMemoryRateLimiter(security_settings.rate_limit_per_minute)

    from fastapi.middleware.cors import CORSMiddleware

    cors_origins = (
        ["*"]
        if security_settings.allowed_origins == ("*",)
        else list(security_settings.allowed_origins)
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=cors_origins != ["*"],
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_middleware(request, call_next):  # type: ignore[no-untyped-def]
        request_id = request.headers.get("x-request-id") or str(uuid4())
        client_key = client_rate_limit_key(request)

        if not limiter.allow(client_key):
            from fastapi.responses import JSONResponse

            response = JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": "rate_limited",
                        "message": "Too many requests. Slow down and try again.",
                        "request_id": request_id,
                    }
                },
            )
            add_security_headers(response.headers, request_id)
            return response

        if not is_public_path(request.url.path, security_settings.public_paths):
            if not internal_header_allowed(request.headers, security_settings):
                from fastapi.responses import JSONResponse

                response = JSONResponse(
                    status_code=403,
                    content={
                        "error": {
                            "code": "internal_header_required",
                            "message": "This route requires an internal server header.",
                            "request_id": request_id,
                        }
                    },
                )
                add_security_headers(response.headers, request_id)
                return response

        response = await call_next(request)
        add_security_headers(response.headers, request_id)
        return response


def websocket_origin_allowed(
    origin: str | None,
    allowed_origins: tuple[str, ...],
) -> bool:
    if "*" in allowed_origins:
        return True
    if origin is None:
        return True
    if origin == "null":
        return True
    if origin in allowed_origins:
        return True
    return is_native_app_origin(origin) or is_private_dev_origin(origin)


def is_native_app_origin(origin: str) -> bool:
    parsed = urlparse(origin)
    return parsed.scheme in NATIVE_APP_ORIGIN_SCHEMES


def is_private_dev_origin(origin: str) -> bool:
    parsed = urlparse(origin)
    host = parsed.hostname
    if not host:
        return False
    if host == "localhost":
        return True
    try:
        address = ip_address(host)
    except ValueError:
        return False
    return address.is_private or address.is_loopback or address.is_link_local


def client_rate_limit_key(request: object) -> str:
    client = getattr(request, "client", None)
    host = getattr(client, "host", None)
    return str(host or "unknown")


def is_public_path(path: str, public_paths: tuple[str, ...]) -> bool:
    return path in public_paths


def internal_header_allowed(
    headers: Mapping[str, str],
    settings: ApiSecuritySettings,
) -> bool:
    if not settings.internal_header_required:
        return True
    if not settings.internal_header_value:
        return False
    return headers.get(settings.internal_header_name) == settings.internal_header_value


def add_security_headers(headers: object, request_id: str) -> None:
    headers["X-Request-ID"] = request_id
    for name, value in DEFAULT_SECURITY_HEADERS.items():
        headers[name] = value


def env_int(env: Mapping[str, str], name: str, default: int) -> int:
    try:
        return int(env.get(name, default))
    except (TypeError, ValueError):
        return default


def env_bool(env: Mapping[str, str], name: str) -> bool:
    return env.get(name, "").lower() in {"1", "true", "yes"}


def split_csv(value: str) -> tuple[str, ...]:
    parts = tuple(part.strip() for part in value.split(",") if part.strip())
    return parts or ("*",)

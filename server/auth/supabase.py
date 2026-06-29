from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable

from server.storage.postgres import PostgresAssistantRepository
from server.storage.repositories import UserRecord

from .services import (
    AuthenticatedIdentity,
    AuthConfigurationError,
    AuthProviderError,
)

HttpTransport = Callable[
    [str, str, dict[str, str], bytes | None],
    tuple[int, dict[str, str], bytes],
]


@dataclass(frozen=True)
class SupabaseUser:
    id: str
    email: str | None


@dataclass(frozen=True)
class SupabaseAuthSession:
    access_token: str
    refresh_token: str
    user: SupabaseUser


class SupabaseAuthClient:
    def __init__(
        self,
        supabase_url: str,
        publishable_key: str,
        transport: HttpTransport | None = None,
    ) -> None:
        if not supabase_url:
            raise AuthConfigurationError("SUPABASE_URL is required.")
        if not publishable_key:
            raise AuthConfigurationError("SUPABASE_PUBLISHABLE_KEY is required.")

        self.supabase_url = supabase_url.rstrip("/")
        self.publishable_key = publishable_key
        self.transport = transport or urllib_transport

    def start_email_otp(self, email: str) -> None:
        self._request(
            "/auth/v1/otp",
            {
                "email": email,
                "create_user": True,
            },
        )

    def verify_email_otp(self, email: str, token: str) -> SupabaseAuthSession:
        payload = self._request(
            "/auth/v1/verify",
            {
                "email": email,
                "token": token,
                "type": "email",
            },
        )
        user_payload = payload.get("user")
        if not isinstance(user_payload, dict):
            raise AuthProviderError("Supabase verify response did not include a user.")

        user_id = user_payload.get("id")
        if not isinstance(user_id, str) or not user_id:
            raise AuthProviderError("Supabase verify response did not include a user id.")

        access_token = payload.get("access_token")
        refresh_token = payload.get("refresh_token")
        if not isinstance(access_token, str) or not isinstance(refresh_token, str):
            raise AuthProviderError("Supabase verify response did not include a session.")

        email_value = user_payload.get("email")
        return SupabaseAuthSession(
            access_token=access_token,
            refresh_token=refresh_token,
            user=SupabaseUser(
                id=user_id,
                email=email_value if isinstance(email_value, str) else email,
            ),
        )

    def verify_token(self, access_token: str) -> SupabaseUser:
        url = f"{self.supabase_url}/auth/v1/user"
        headers = {
            "apikey": self.publishable_key,
            "Authorization": f"Bearer {access_token}",
        }
        status, _headers, body = self.transport("GET", url, headers, None)
        if status < 200 or status >= 300:
            message = body.decode("utf-8", errors="replace")
            raise AuthProviderError(f"Token verification failed: {status} {message}")
        try:
            data = json.loads(body.decode("utf-8"))
        except json.JSONDecodeError as error:
            raise AuthProviderError("Supabase user response was not valid JSON.") from error
        user_id = data.get("id")
        if not isinstance(user_id, str) or not user_id:
            raise AuthProviderError("Supabase user response did not include a user id.")
        email = data.get("email")
        return SupabaseUser(id=user_id, email=email if isinstance(email, str) else None)

    def _request(self, path: str, payload: dict[str, object]) -> dict[str, object]:
        url = f"{self.supabase_url}{path}"
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "apikey": self.publishable_key,
            "Authorization": f"Bearer {self.publishable_key}",
            "Content-Type": "application/json",
        }
        status, _headers, response_body = self.transport("POST", url, headers, body)
        if status < 200 or status >= 300:
            message = response_body.decode("utf-8", errors="replace")
            raise AuthProviderError(f"Supabase auth request failed: {status} {message}")

        if not response_body:
            return {}

        try:
            decoded = json.loads(response_body.decode("utf-8"))
        except json.JSONDecodeError as error:
            raise AuthProviderError("Supabase auth response was not valid JSON.") from error
        if not isinstance(decoded, dict):
            raise AuthProviderError("Supabase auth response was not a JSON object.")
        return decoded


class SupabaseTerminalAuthService:
    def __init__(
        self,
        auth_client: SupabaseAuthClient,
        repository: PostgresAssistantRepository,
    ) -> None:
        self.auth_client = auth_client
        self.repository = repository

    def start_email_otp(self, email: str) -> None:
        self.auth_client.start_email_otp(email)

    def verify_email_otp(self, email: str, token: str) -> AuthenticatedIdentity:
        auth_session = self.auth_client.verify_email_otp(email, token)
        profile_email = auth_session.user.email or email
        self.repository.upsert_profile(
            UserRecord(
                id=auth_session.user.id,
                display_name=display_name_from_email(profile_email),
                email=profile_email,
            )
        )
        assistant_session = self.repository.create_assistant_session(
            user_id=auth_session.user.id,
            client_kind="terminal",
        )
        return AuthenticatedIdentity(
            user_id=auth_session.user.id,
            email=profile_email,
            session_id=assistant_session.id,
        )


def urllib_transport(
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes | None,
) -> tuple[int, dict[str, str], bytes]:
    request = urllib.request.Request(url, data=body or None, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read()
    except urllib.error.URLError as error:
        raise AuthProviderError(f"Could not reach Supabase auth: {error.reason}") from error


def display_name_from_email(email: str | None) -> str:
    if not email:
        return "Blob user"
    return email.split("@", maxsplit=1)[0] or email

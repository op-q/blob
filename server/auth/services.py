from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class AuthenticatedIdentity:
    user_id: str
    email: str | None
    session_id: str


class EmailOtpAuthService(Protocol):
    def start_email_otp(self, email: str) -> None:
        """Send an email one-time passcode."""

    def verify_email_otp(self, email: str, token: str) -> AuthenticatedIdentity:
        """Verify a one-time passcode and return the assistant identity."""


class AuthConfigurationError(RuntimeError):
    pass


class AuthProviderError(RuntimeError):
    pass

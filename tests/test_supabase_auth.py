import json
import unittest

from server.auth.services import AuthProviderError
from server.auth.supabase import (
    SupabaseAuthClient,
    SupabaseTerminalAuthService,
    SupabaseUser,
)
from server.storage.repositories import AssistantSessionRecord, UserRecord


class SupabaseAuthClientTests(unittest.TestCase):
    def test_start_email_otp_posts_to_supabase_auth_endpoint(self) -> None:
        transport = FakeTransport(response_body=b"{}")
        client = SupabaseAuthClient(
            "https://project.supabase.co/",
            "sb_publishable_test",
            transport=transport,
        )

        client.start_email_otp("o@example.com")

        request = transport.requests[0]
        self.assertEqual(request["method"], "POST")
        self.assertEqual(request["url"], "https://project.supabase.co/auth/v1/otp")
        self.assertEqual(request["headers"]["apikey"], "sb_publishable_test")
        self.assertEqual(request["headers"]["Authorization"], "Bearer sb_publishable_test")
        self.assertEqual(
            json.loads(request["body"].decode("utf-8")),
            {"email": "o@example.com", "create_user": True},
        )

    def test_verify_email_otp_returns_auth_session(self) -> None:
        transport = FakeTransport(
            response_body=json.dumps(
                {
                    "access_token": "access",
                    "refresh_token": "refresh",
                    "user": {
                        "id": "user-1",
                        "email": "o@example.com",
                    },
                }
            ).encode("utf-8")
        )
        client = SupabaseAuthClient(
            "https://project.supabase.co",
            "sb_publishable_test",
            transport=transport,
        )

        session = client.verify_email_otp("o@example.com", "123456")

        request = transport.requests[0]
        self.assertEqual(request["url"], "https://project.supabase.co/auth/v1/verify")
        self.assertEqual(
            json.loads(request["body"].decode("utf-8")),
            {"email": "o@example.com", "token": "123456", "type": "email"},
        )
        self.assertEqual(session.access_token, "access")
        self.assertEqual(session.refresh_token, "refresh")
        self.assertEqual(session.user, SupabaseUser(id="user-1", email="o@example.com"))

    def test_http_error_raises_auth_provider_error(self) -> None:
        transport = FakeTransport(status=400, response_body=b'{"msg":"bad token"}')
        client = SupabaseAuthClient(
            "https://project.supabase.co",
            "sb_publishable_test",
            transport=transport,
        )

        with self.assertRaises(AuthProviderError):
            client.verify_email_otp("o@example.com", "bad")


class SupabaseTerminalAuthServiceTests(unittest.TestCase):
    def test_verify_email_otp_upserts_profile_and_creates_assistant_session(self) -> None:
        auth_client = FakeAuthClient()
        repository = FakeAssistantRepository()
        service = SupabaseTerminalAuthService(auth_client, repository)

        identity = service.verify_email_otp("o@example.com", "123456")

        self.assertEqual(repository.profile, UserRecord("user-1", "o", "o@example.com"))
        self.assertEqual(repository.created_session_user_id, "user-1")
        self.assertEqual(identity.user_id, "user-1")
        self.assertEqual(identity.email, "o@example.com")
        self.assertEqual(identity.session_id, "session-1")


class FakeTransport:
    def __init__(self, status: int = 200, response_body: bytes = b"") -> None:
        self.status = status
        self.response_body = response_body
        self.requests: list[dict[str, object]] = []

    def __call__(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes,
    ) -> tuple[int, dict[str, str], bytes]:
        self.requests.append(
            {
                "method": method,
                "url": url,
                "headers": headers,
                "body": body,
            }
        )
        return self.status, {}, self.response_body


class FakeAuthClient:
    def start_email_otp(self, email: str) -> None:
        self.email = email

    def verify_email_otp(self, email: str, token: str):  # type: ignore[no-untyped-def]
        self.verified = (email, token)
        return type(
            "AuthSession",
            (),
            {
                "user": SupabaseUser(id="user-1", email=email),
                "access_token": "access",
                "refresh_token": "refresh",
            },
        )()


class FakeAssistantRepository:
    def __init__(self) -> None:
        self.profile: UserRecord | None = None
        self.created_session_user_id: str | None = None

    def upsert_profile(self, user: UserRecord) -> None:
        self.profile = user

    def create_assistant_session(
        self,
        user_id: str,
        client_kind: str = "terminal",
    ) -> AssistantSessionRecord:
        self.created_session_user_id = user_id
        return AssistantSessionRecord(
            id="session-1",
            user_id=user_id,
            client_kind=client_kind,
        )


if __name__ == "__main__":
    unittest.main()

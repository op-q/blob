import unittest

from server.assistant_api.security import (
    ApiSecuritySettings,
    InMemoryRateLimiter,
    internal_header_allowed,
    websocket_origin_allowed,
)


class ApiSecurityTests(unittest.TestCase):
    def test_rate_limiter_allows_until_bucket_is_full(self) -> None:
        now = 1000.0
        limiter = InMemoryRateLimiter(limit=2, clock=lambda: now)

        self.assertTrue(limiter.allow("client-1"))
        self.assertTrue(limiter.allow("client-1"))
        self.assertFalse(limiter.allow("client-1"))

    def test_rate_limiter_expires_old_entries(self) -> None:
        current = {"now": 1000.0}
        limiter = InMemoryRateLimiter(limit=1, clock=lambda: current["now"])

        self.assertTrue(limiter.allow("client-1"))
        current["now"] = 1061.0
        self.assertTrue(limiter.allow("client-1"))

    def test_internal_header_is_optional_by_default(self) -> None:
        settings = ApiSecuritySettings()

        self.assertTrue(internal_header_allowed({}, settings))

    def test_internal_header_can_be_required(self) -> None:
        settings = ApiSecuritySettings(
            internal_header_required=True,
            internal_header_value="secret",
        )

        self.assertFalse(internal_header_allowed({}, settings))
        self.assertTrue(
            internal_header_allowed({"x-blob-internal": "secret"}, settings)
        )

    def test_websocket_origin_allowlist(self) -> None:
        self.assertTrue(websocket_origin_allowed("https://example.com", ("*",)))
        self.assertTrue(websocket_origin_allowed(None, ("https://example.com",)))
        self.assertTrue(
            websocket_origin_allowed(
                "https://example.com",
                ("https://example.com",),
            )
        )
        self.assertTrue(
            websocket_origin_allowed(
                "http://10.107.49.71:8081",
                ("https://example.com",),
            )
        )
        self.assertTrue(websocket_origin_allowed("null", ("https://example.com",)))
        self.assertTrue(
            websocket_origin_allowed(
                "exp://10.107.49.71:8081",
                ("https://example.com",),
            )
        )
        self.assertTrue(
            websocket_origin_allowed(
                "exp+blob-mobile://expo-development-client",
                ("https://example.com",),
            )
        )
        self.assertFalse(
            websocket_origin_allowed(
                "https://evil.example",
                ("https://example.com",),
            )
        )


if __name__ == "__main__":
    unittest.main()

import io
import json
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

from server.connectors.codex_cloud import CODEX_ACTIONS, CodexCloudConnector
from server.connectors.services import ServiceRequest


def _check_key_request(credentials=None):
    return ServiceRequest(
        service_name="codex_cloud",
        action_name="check_key",
        parameters={},
        credentials=credentials if credentials is not None else {"key": "sk-test"},
    )


class CodexKeyCheckTests(unittest.TestCase):
    def test_check_key_action_exists(self):
        action = next(action for action in CODEX_ACTIONS if action.name == "check_key")

        self.assertFalse(action.requires_approval)
        self.assertEqual(action.risk_level, "read")

    @patch("server.connectors.codex_cloud.urlopen")
    def test_live_key(self, mock_urlopen):
        response = Mock()
        response.read.return_value = json.dumps(
            {"data": [{"id": "gpt-4o-mini"}]}
        ).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = response

        result = CodexCloudConnector().run(_check_key_request())

        self.assertEqual(result.data, {"ok": True, "status": 200, "models": 1})
        self.assertIn("live", result.summary)

    @patch("server.connectors.codex_cloud.urlopen")
    def test_rejected_key(self, mock_urlopen):
        mock_urlopen.side_effect = HTTPError(
            url="https://api.openai.com/v1/models",
            code=401,
            msg="Unauthorized",
            hdrs=None,
            fp=io.BytesIO(b""),
        )

        result = CodexCloudConnector().run(_check_key_request())

        self.assertEqual(result.data, {"ok": False, "status": 401})
        self.assertIn("rejected", result.summary)

    @patch("server.connectors.codex_cloud.urlopen")
    def test_network_down(self, mock_urlopen):
        mock_urlopen.side_effect = URLError("dns fail")

        result = CodexCloudConnector().run(_check_key_request())

        self.assertFalse(result.data["ok"])
        self.assertIsNone(result.data["status"])
        self.assertIn("network error", result.summary)

    @patch("server.connectors.codex_cloud.urlopen")
    def test_no_key_stored(self, mock_urlopen):
        result = CodexCloudConnector().run(_check_key_request(credentials={}))

        self.assertEqual(result.data, {"configured": False})
        mock_urlopen.assert_not_called()


if __name__ == "__main__":
    unittest.main()

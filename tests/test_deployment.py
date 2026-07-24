import unittest
from unittest.mock import patch

from server.deployment import (
    DeploymentConfigurationError,
    operating_mode_from_environment,
    self_hosted_token_is_valid,
)


class DeploymentConfigurationTests(unittest.TestCase):
    def test_local_is_the_default(self) -> None:
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(operating_mode_from_environment(), "local")

    def test_all_three_deployment_modes_are_explicit(self) -> None:
        for mode in ("local", "hosted", "self_hosted"):
            with self.subTest(mode=mode), patch.dict(
                "os.environ",
                {"BLOB_MODE": mode},
                clear=True,
            ):
                self.assertEqual(operating_mode_from_environment(), mode)

    def test_unknown_deployment_mode_fails_closed(self) -> None:
        with patch.dict(
            "os.environ",
            {"BLOB_MODE": "magic_cloud"},
            clear=True,
        ):
            with self.assertRaises(DeploymentConfigurationError) as raised:
                operating_mode_from_environment()
        self.assertIn("local, hosted, self_hosted", str(raised.exception))

    def test_self_hosted_token_requires_at_least_32_characters(self) -> None:
        self.assertFalse(self_hosted_token_is_valid({}))
        self.assertFalse(
            self_hosted_token_is_valid({"BLOB_SELF_HOSTED_TOKEN": "short"})
        )
        self.assertTrue(
            self_hosted_token_is_valid(
                {"BLOB_SELF_HOSTED_TOKEN": "x" * 32}
            )
        )


if __name__ == "__main__":
    unittest.main()

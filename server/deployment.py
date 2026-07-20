from __future__ import annotations

import os
from collections.abc import Mapping


SUPPORTED_BLOB_MODES = frozenset({"local", "hosted", "self_hosted"})
MIN_SELF_HOSTED_TOKEN_LENGTH = 32


class DeploymentConfigurationError(ValueError):
    pass


def operating_mode_from_environment(
    env: Mapping[str, str] | None = None,
) -> str:
    values = env if env is not None else os.environ
    value = values.get("BLOB_MODE", "local").strip().lower() or "local"
    if value not in SUPPORTED_BLOB_MODES:
        raise DeploymentConfigurationError(
            "BLOB_MODE must be one of: local, hosted, self_hosted."
        )
    return value


def self_hosted_token_from_environment(
    env: Mapping[str, str] | None = None,
) -> str:
    values = env if env is not None else os.environ
    return values.get("BLOB_SELF_HOSTED_TOKEN", "").strip()


def self_hosted_token_is_valid(
    env: Mapping[str, str] | None = None,
) -> bool:
    return len(self_hosted_token_from_environment(env)) >= MIN_SELF_HOSTED_TOKEN_LENGTH

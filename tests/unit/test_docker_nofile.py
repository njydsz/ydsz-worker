"""Every shipped Compose entry point gives multi-agent servers enough fds."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml


@pytest.mark.parametrize(
    "relative_path",
    [
        "deploy/docker/docker-compose.yml",
        "deploy/docker/docker-compose.cn.yml",
        "deploy/docker/docker-compose.mobile.yml",
    ],
)
def test_ydsz_container_has_explicit_nofile_limit(relative_path):
    root = Path(__file__).resolve().parents[2]
    compose = yaml.safe_load((root / relative_path).read_text(encoding="utf-8"))
    limit = compose["services"]["ydsz"]["ulimits"]["nofile"]
    assert limit["soft"] >= 65535
    assert limit["hard"] >= limit["soft"]

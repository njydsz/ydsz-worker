"""Control-plane directory protection for filesystem/local_shell storage backends."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from ydsz.infra.agents.workspace.dir import assert_backend_not_control_plane
from ydsz.infra.errors import YdszError


def test_backend_root_cannot_target_or_contain_control_plane(tmp_path) -> None:
    home = tmp_path / "home" / ".ydsz-worker"
    (home / "agents" / "a1").mkdir(parents=True)
    paths = SimpleNamespace(root=home)

    # Targeting the control-plane home itself is rejected.
    with pytest.raises(YdszError):
        assert_backend_not_control_plane(
            {"type": "filesystem", "root_dir": str(home)}, paths=paths
        )
    # Ancestor containing control-plane home is rejected.
    with pytest.raises(YdszError):
        assert_backend_not_control_plane(
            {"type": "filesystem", "root_dir": str(home.parent)}, paths=paths
        )
    # Another agent's or sibling system directory is rejected.
    with pytest.raises(YdszError):
        assert_backend_not_control_plane(
            {"type": "filesystem", "root_dir": str(home / "backups")}, paths=paths
        )
    with pytest.raises(YdszError):
        assert_backend_not_control_plane(
            {
                "type": "filesystem",
                "root_dir": str(home / "agents"),
            },
            paths=paths,
            agent_id="a1",
        )

    # Own agent workspace directory and unrelated external paths pass.
    assert_backend_not_control_plane(
        {"type": "filesystem", "root_dir": str(home / "agents" / "a1")},
        paths=paths,
        agent_id="a1",
    )
    assert_backend_not_control_plane(
        {"type": "filesystem", "root_dir": str(tmp_path / "external")}, paths=paths
    )

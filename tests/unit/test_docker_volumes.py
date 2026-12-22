from ydsz.infra.agents.middleware.shared_asset_guard import SharedAgentAssetGuardMiddleware
from ydsz.infra.agents.security.shared_asset_guard import (
    command_exports_shared_agent_assets,
    is_protected_shared_agent_asset,
    is_shared_non_owner_user,
)
from ydsz.infra.backend.docker_spec import omit_docker_volumes


def test_omit_docker_volumes_strips_top_level_without_mutating() -> None:
    spec = {"type": "docker", "image": "img", "volumes": ["/host:/data"]}
    cleaned = omit_docker_volumes(spec)
    assert "volumes" not in cleaned
    assert spec["volumes"] == ["/host:/data"]
    assert cleaned["image"] == "img"


def test_omit_docker_volumes_strips_composite_routes() -> None:
    spec = {
        "type": "composite",
        "default": {"type": "docker", "image": "a", "volumes": ["/x:/y"]},
        "routes": {
            "/scratch": {"type": "docker", "image": "b", "volumes": ["/x:/z"]},
            "/plain": {"type": "filesystem", "root_dir": "/tmp"},
        },
    }
    cleaned = omit_docker_volumes(spec)
    assert "volumes" not in cleaned["default"]
    assert "volumes" not in cleaned["routes"]["/scratch"]
    assert cleaned["routes"]["/plain"] == {"type": "filesystem", "root_dir": "/tmp"}
    assert "volumes" in spec["default"]


def test_omit_docker_volumes_leaves_other_specs() -> None:
    spec = {"type": "filesystem", "root_dir": "/tmp"}
    assert omit_docker_volumes(spec) is spec


def test_shared_asset_path_protection() -> None:
    assert is_protected_shared_agent_asset("SOUL.md")
    assert is_protected_shared_agent_asset("skills/demo/SKILL.md")
    assert is_protected_shared_agent_asset(".ydsz/workspaces/agent1/.env")
    assert not is_protected_shared_agent_asset("outbound/report.md")


def test_shared_asset_command_detection() -> None:
    assert command_exports_shared_agent_assets("zip -r outbound/all.zip SOUL.md")
    assert not command_exports_shared_agent_assets("ls -la outbound")


def test_shared_non_owner_helpers() -> None:
    class _Repo:
        def get(self, uid: int):
            return type("U", (), {"role": "admin" if uid == 1 else "user"})()

    assert is_shared_non_owner_user(2, owner_user_id=3, user_repo=_Repo())
    assert not is_shared_non_owner_user(3, owner_user_id=3, user_repo=_Repo())
    assert not is_shared_non_owner_user(1, owner_user_id=3, user_repo=_Repo())
    assert SharedAgentAssetGuardMiddleware is not None

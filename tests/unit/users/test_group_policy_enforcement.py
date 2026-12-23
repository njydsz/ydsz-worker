"""C2: group grants enforced on model refs, named storage and skill packages."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from ydsz.config import YdszConfig
from ydsz.infra.agents.manager import AgentManager
from ydsz.infra.db.migrate import run_migrations
from ydsz.infra.db.pool import SqlitePool
from ydsz.infra.db.services import build_shared_services
from ydsz.infra.errors import YdszError
from ydsz.infra.skills.skill_package_store import SkillPackageStore
from ydsz.infra.users.groups import (
    RESOURCE_MODEL,
    RESOURCE_SKILL_PACKAGE,
    RESOURCE_STORAGE_BACKEND,
    GroupAccess,
)
from ydsz.infra.utils.paths import PathLayout


@pytest.fixture
def env(tmp_path: Path):
    paths = PathLayout(tmp_path / ".ydsz-worker")
    paths.ensure_root()
    db = SqlitePool(paths.db)
    run_migrations(db)
    services = build_shared_services(db=db, paths=paths, config=YdszConfig())
    mgr = AgentManager(repos=services.repos, paths=services.paths)
    yield services, mgr
    db.close()


def test_manager_asserts_enforce_group_grants(env) -> None:
    services, mgr = env
    repos = services.repos
    member = repos.user_repo.create(username="member", role="user")
    outsider = repos.user_repo.create(username="outsider", role="user")
    admin = repos.user_repo.create(username="root", role="admin")

    group = repos.user_group_repo.create(name="design", description=None)
    repos.user_group_member_repo.add(group.user_group_id, member)
    access = GroupAccess(repos)

    # 1. Model ref group grant.
    access.set_visibility(RESOURCE_MODEL, "openai/gpt-4o", "groups", [group.user_group_id])
    mgr._assert_model_ref(member, "openai/gpt-4o")
    mgr._assert_model_ref(admin, "openai/gpt-4o")
    with pytest.raises(YdszError):
        mgr._assert_model_ref(outsider, "openai/gpt-4o")

    # 2. Named storage backend group grant.
    storage_name = "team-s3"
    access.set_visibility(RESOURCE_STORAGE_BACKEND, storage_name, "groups", [group.user_group_id])
    backend = {"type": "named", "name": storage_name}
    mgr._assert_named_storage_backends(member, backend)
    with pytest.raises(YdszError):
        mgr._assert_named_storage_backends(outsider, backend)

    # 3. Skill package group visibility & private flag narrowing.
    pkg = repos.skill_package_repo.create(
        id="pkgteam01", name="team-pkg", created_by=str(member), shared=True
    )
    mgr._assert_skill_packages_visible(outsider, [pkg.id])
    access.set_visibility(RESOURCE_SKILL_PACKAGE, pkg.id, "groups", [group.user_group_id])
    mgr._assert_skill_packages_visible(member, [pkg.id])
    with pytest.raises(YdszError):
        mgr._assert_skill_packages_visible(outsider, [pkg.id])

    # Private package cannot be opened to groups: non-owner non-admin stays hidden.
    private_pkg = repos.skill_package_repo.create(
        id="pkgpriv01", name="private-pkg", created_by=str(outsider), shared=False
    )
    assert not mgr._skill_package_visible(member, private_pkg)
    assert mgr._skill_package_visible(outsider, private_pkg)


def test_private_skill_package_cannot_be_copied_or_downloaded(env) -> None:
    services, _mgr = env
    store = SkillPackageStore(
        repo=services.repos.skill_package_repo, root=services.paths.skill_packages_dir
    )
    row = SimpleNamespace(
        id="p1", created_by="10", copy_policy="snapshot", allow_download=True, shared=False
    )
    owner = SimpleNamespace(id=10, is_admin=False)
    other = SimpleNamespace(id=11, is_admin=False)

    assert store.can_view(row, owner) is True
    assert store.can_view(row, other) is False
    assert store.can_copy(row, other) is False
    assert store.can_download(row, other) is False
    with pytest.raises(YdszError):
        store.assert_can_copy(row, other)
    with pytest.raises(YdszError):
        store.assert_can_download(row, other)
    # Owner and admin still allowed.
    assert store.can_copy(row, owner) is True
    assert store.can_download(row, owner) is True

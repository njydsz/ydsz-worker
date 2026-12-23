from types import SimpleNamespace

from ydsz.infra.agents.providers.references import (
    _uses_named_provider,
    clear_preferred_models_for_provider,
    collect_provider_references,
)


class _AgentRepo:
    def list_all(self):
        return [
            SimpleNamespace(
                agent_id="a1",
                name="Alpha",
                default_model="acme/gpt",
                config_json='{"providers": ["acme"], "memory": {"aux_model": "acme/mini"}}',
            ),
            SimpleNamespace(
                agent_id="a2",
                name="Beta",
                default_model="acme2/gpt",
                config_json='{"providers": ["acme2"], "memory": {}}',
            ),
        ]


class _Settings:
    def __init__(self):
        self.values = {"active_model": "acme/chat"}

    def get(self, key):
        return self.values.get(key)

    def get_active_model(self):
        return "acme", "chat"


class _Threads:
    def list_persisted_model_refs(self):
        return [("t1", "Pinned", "acme/chat"), ("t2", None, "other/x")]


class _Users:
    def __init__(self):
        self.rows = [
            SimpleNamespace(
                id=1, preferences_json='{"preferred_model": "acme/chat", "theme": "light"}'
            )
        ]
        self.saved = {}

    def list(self, include_disabled=False):
        return self.rows

    def set_preferences_json(self, uid, raw):
        self.saved[uid] = raw


def test_named_provider_boundary() -> None:
    assert _uses_named_provider("acme/model", "acme")
    assert _uses_named_provider("acme", "acme")
    assert not _uses_named_provider("acme2/model", "acme")


def test_collect_provider_references_reports_all_locations() -> None:
    refs = collect_provider_references(
        agent_repo=_AgentRepo(),
        settings_repo=_Settings(),
        thread_repo=_Threads(),
        provider_id=5,
        provider_name="acme",
    )
    kinds = sorted(ref.kind for ref in refs)
    assert kinds == [
        "active_model",
        "agent_default_model",
        "agent_providers",
        "aux_model_agent",
        "thread_model",
    ]
    assert all(ref.name != "Beta" for ref in refs)


def test_clear_preferred_models_drops_only_provider_pin() -> None:
    users = _Users()
    clear_preferred_models_for_provider(users, "acme")
    assert "preferred_model" not in users.saved[1]
    assert "theme" in users.saved[1]

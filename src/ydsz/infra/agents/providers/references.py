"""Persisted selections that still name a provider.

Checks every place the workspace stores a provider selection and reports where
each one is edited so a delete can be refused with actionable sentences.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from ydsz.i18n import tr
from ydsz.infra.errors import ErrorCode, YdszError
from ydsz.infra.users.preferences import (
    get_preferred_model_from_json,
    merge_model_preferences_json,
)


@dataclass(frozen=True)
class ProviderReference:
    """One stored selection that still points at a provider."""

    kind: str
    name: str = ""
    agent_id: str = ""
    thread_id: str = ""
    model: str = ""
    provider_id: str = ""

    def as_dict(self) -> dict[str, str]:
        data = {"kind": self.kind}
        for key in ("name", "agent_id", "thread_id", "model", "provider_id"):
            value = getattr(self, key)
            if value:
                data[key] = value
        return data


def _uses_named_provider(ref: str | None, provider_name: str) -> bool:
    text = (ref or "").strip()
    if not text or not provider_name:
        return False
    if text == provider_name:
        return True
    return text.startswith(f"{provider_name}/")


def _is_true(value: str | None) -> bool:
    if value is None:
        return False
    text = value.strip()
    if text.lower() == "true":
        return True
    try:
        return json.loads(text) is True
    except json.JSONDecodeError:
        return False


def _config(row: Any) -> dict[str, Any]:
    raw = getattr(row, "config_json", None) or "{}"
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _setting(settings_repo: Any, key: str) -> str:
    if settings_repo is None:
        return ""
    return (settings_repo.get(key) or "").strip()


def collect_provider_references(
    *,
    agent_repo: Any,
    settings_repo: Any,
    thread_repo: Any,
    provider_id: int,
    provider_name: str,
) -> list[ProviderReference]:
    """Return every persisted selection that still uses this provider.

    A user's preferred chat model is not included. Delete clears that
    preference instead of refusing.
    """
    refs: list[ProviderReference] = []
    pid = str(provider_id)
    for row in agent_repo.list_all():
        cfg = _config(row)
        providers = cfg.get("providers") or []
        if isinstance(providers, list) and provider_name in providers:
            refs.append(
                ProviderReference(
                    kind="agent_providers",
                    name=str(row.name or ""),
                    agent_id=str(row.agent_id or ""),
                )
            )
        default_model = (getattr(row, "default_model", None) or "").strip()
        if _uses_named_provider(default_model, provider_name):
            refs.append(
                ProviderReference(
                    kind="agent_default_model",
                    name=str(row.name or ""),
                    agent_id=str(row.agent_id or ""),
                    model=default_model,
                )
            )
        memory = cfg.get("memory")
        if isinstance(memory, dict):
            aux = memory.get("aux_model")
            if isinstance(aux, str) and _uses_named_provider(aux, provider_name):
                refs.append(
                    ProviderReference(
                        kind="aux_model_agent",
                        name=str(row.name or ""),
                        agent_id=str(row.agent_id or ""),
                        model=aux.strip(),
                    )
                )
    if settings_repo is not None:
        active_name, active_model = settings_repo.get_active_model()
        active_ref = f"{active_name}/{active_model}" if active_name and active_model else ""
        if _uses_named_provider(active_ref, provider_name):
            refs.append(ProviderReference(kind="active_model", model=active_ref))
        _collect_knowledge_slots(settings_repo, pid, refs)
    if thread_repo is not None:
        lister = getattr(thread_repo, "list_persisted_model_refs", None)
        if callable(lister):
            for thread_id, title, model_ref in lister():
                if _uses_named_provider(model_ref, provider_name):
                    label = (title or "").strip() or thread_id
                    refs.append(
                        ProviderReference(
                            kind="thread_model",
                            name=label,
                            thread_id=thread_id,
                            model=model_ref,
                        )
                    )
    return refs


def clear_preferred_models_for_provider(user_repo: Any, provider_name: str) -> None:
    """Drop user chat preferences that name this provider. Other preferences stay."""
    if user_repo is None or not provider_name:
        return
    for row in user_repo.list(include_disabled=True):
        raw = getattr(row, "preferences_json", None)
        preferred = get_preferred_model_from_json(raw)
        if not _uses_named_provider(preferred, provider_name):
            continue
        user_repo.set_preferences_json(
            row.id,
            merge_model_preferences_json(raw, preferred_model=None),
        )


def _collect_knowledge_slots(
    settings_repo: Any,
    provider_id: str,
    refs: list[ProviderReference],
) -> None:
    embedding_backend = _setting(settings_repo, "knowledge_embedding_backend") or "onnx"
    embedding_provider = _setting(settings_repo, "knowledge_embedding_provider_id")
    if (
        _is_true(_setting(settings_repo, "knowledge_bases_enabled") or None)
        and embedding_backend == "remote"
        and embedding_provider == provider_id
    ):
        refs.append(
            ProviderReference(
                kind="knowledge_embedding",
                provider_id=provider_id,
                model=_setting(settings_repo, "knowledge_embedding_model"),
            )
        )
    ocr_backend = _setting(settings_repo, "knowledge_ocr_backend") or "onnx"
    ocr_provider = _setting(settings_repo, "knowledge_ocr_provider_id")
    if (
        _is_true(_setting(settings_repo, "knowledge_ocr_enabled") or None)
        and ocr_backend == "remote"
        and ocr_provider == provider_id
    ):
        refs.append(
            ProviderReference(
                kind="knowledge_ocr",
                provider_id=provider_id,
                model=_setting(settings_repo, "knowledge_ocr_model"),
            )
        )


def describe_provider_reference(ref: ProviderReference, locale: str) -> str:
    """One sentence naming the selection and the screen that can change it."""
    model = ref.model or "—"
    name = ref.name or ref.agent_id or ref.thread_id or "—"
    return tr(
        f"providerReference.{ref.kind}",
        locale,
        name=name,
        model=model,
        provider_id=ref.provider_id or "—",
    )


def provider_in_use_error(refs: list[ProviderReference], *, locale: str) -> YdszError:
    """409 carrying the same sentences the delete dialog and the CLI print."""
    described = [
        {**ref.as_dict(), "text": describe_provider_reference(ref, locale)} for ref in refs
    ]
    summary = tr("errors.PROVIDER_REFERENCED", locale)
    guide = summary + "\n" + "\n".join(f"- {item['text']}" for item in described)
    return YdszError(
        ErrorCode.PROVIDER_REFERENCED,
        guide,
        details={"references": described},
    )

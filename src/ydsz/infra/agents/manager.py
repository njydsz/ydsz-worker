"""AgentManager — process-wide singleton managing all HarnessAgent instances."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import random
import shutil
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager, suppress
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from ydsz_harness import HarnessAgent, HarnessAgentConfig, HarnessAgentManager
from ydsz_harness.backends import (
    destroy_persistent_sandbox,
    e2b_compat_spec_lifecycle,
    e2b_compat_spec_scope,
    spec_has_ephemeral_sandbox,
    spec_has_remote_sandbox,
)
from ydsz_harness.registry import AgentEntry
from ydsz_harness.security.models import SecurityPolicy

from ydsz.i18n.domains.agents import (
    AGENT_START_TIMEOUT,
    NO_MODELS_CONFIGURED,
    format_agent_start_error,
)
from ydsz.infra.agents.acp import (
    attach_managed_turn,
    install_acp_file_edits,
    install_acp_permission_queue,
    install_acp_tool_titles,
)
from ydsz.infra.agents.memory.backend import memory_backend_from_agent_config
from ydsz.infra.agents.memory.settings import (
    _HARNESS_AGENT_CONFIG_FIELDS,
    _memory_extract_settings,
    _memory_namespace,
)
from ydsz.infra.agents.memory.slim import MemorySlimCoordinator
from ydsz.infra.agents.memory_shared_access import shared_memory_tools
from ydsz.infra.agents.providers import ProviderStore, sync_providers_to_harness
from ydsz.infra.agents.providers.health import (
    ModelHealthRegistry,
    provider_status,
    transient_model_failure,
)
from ydsz.infra.agents.security import SecuritySettingsStore, ToolGuardRulesStore
from ydsz.infra.agents.security.hitl_session import (
    HitlSessionPolicyStore,
    apply_session_bypass,
    hitl_thread_scope,
    thread_id_from_request,
)
from ydsz.infra.agents.settings.acp import ACPSettingsStore
from ydsz.infra.agents.settings.cls_observability import (
    ClsAgentApplication,
    ClsObservabilitySettings,
    ClsObservabilitySettingsStore,
    env_cls_enabled,
    env_cls_harness_config,
    env_cls_settings,
    probe_env_cls_connection,
)
from ydsz.infra.agents.settings.decision import DecisionSettings, DecisionSettingsStore
from ydsz.infra.agents.settings.langfuse import LangfuseSettings, LangfuseSettingsStore
from ydsz.infra.agents.settings.media_generation import (
    MediaGenerationSettings,
    MediaGenerationSettingsStore,
    MediaProviderUpdate,
)
from ydsz.infra.agents.settings.memory_defaults import (
    GlobalMemoryDefaults,
    infer_aux_model_mode,
    infer_extract_rules_mode,
    load_global_memory_defaults,
    resolve_effective_memory_defaults,
    save_global_memory_defaults,
)
from ydsz.infra.agents.settings.profile import (
    dump_id_list,
    dumps_config,
    extract_profile_from_config,
    id_list_from_row,
    overlay_skill_package_ids,
    parse_config_json,
    strip_profile_config,
)
from ydsz.infra.agents.settings.runtime_limits import (
    AGENT_RUNTIME_CONFIG_KEYS,
    apply_agent_runtime_to_stream_request,
    merge_agent_runtime_values,
    resolve_model_retry,
)
from ydsz.infra.agents.settings.runtime_limits import (
    resolve_context_max_tokens as config_context_max_tokens,
)
from ydsz.infra.agents.spec import (
    AgentCreateSpec,
    _sanitize_bound_mcp_tools,
    validate_custom_agent_id,
)
from ydsz.infra.backend.adapter import cube_spec_scope
from ydsz.infra.backend.docker_spec import (
    enrich_docker_backend_spec,
    inject_docker_global_environment,
    omit_docker_volumes,
)
from ydsz.infra.backend.resolver import (
    default_agent_backend_spec,
    resolve_agent_backend_spec,
    windows_neutralize_host_root,
)
from ydsz.infra.connectors.builder import (
    build_mcp_server_configs_for_user,
    gateway_mcp_server_names,
    inject_missing_gateway_tools,
)
from ydsz.infra.connectors.service import ConnectorService
from ydsz.infra.db.repos.audit import ACTOR_SYSTEM
from ydsz.infra.errors import ErrorCode, YdszError
from ydsz.infra.skills.presentation import apply_skill_presentation, localize_skill_summary
from ydsz.infra.skills.skill_package_store import SkillPackageStore
from ydsz.infra.skills.workspace_catalog import (
    list_workspace_skill_summaries,
    repair_workspace_skill_manifests,
)
from ydsz.infra.utils.locale import Locale
from ydsz.infra.utils.turn_failure import turn_model_scope
from ydsz.infra.utils.ulid import new_short_id

if TYPE_CHECKING:
    from ydsz.config import YdszConfig
    from ydsz.infra.agents.experts.catalog import ExpertCatalog
    from ydsz.infra.agents.plugins.manager import PluginManager
    from ydsz.infra.cron.manager import CronManager
    from ydsz.infra.db.repos.agents import AgentRow
    from ydsz.infra.db.services import RepoBundle
    from ydsz.infra.proactive.scheduler import ProactiveCareScheduler
    from ydsz.infra.utils.paths import PathLayout

logger = logging.getLogger(__name__)


def _model_retry_on_failure(
    exc: Exception,
    *,
    agent_id: str = "",
    manager: AgentManager | None = None,
) -> str:
    # Legacy formatter for callers that explicitly request a recovery prompt.
    # Active agents use on_failure="error"; their entry points log the exception.
    from ydsz.i18n.domains.stream import exception_display_message, model_retry_failure_prompt
    from ydsz.infra.agents.security.hitl_session import current_hitl_thread_id
    from ydsz.infra.metrics import METRICS
    from ydsz.infra.utils.turn_failure import current_turn_model, log_turn_failure

    thread_id = current_hitl_thread_id() or ""
    model = current_turn_model()
    if not model and manager is not None and agent_id and thread_id:
        with suppress(Exception):
            model = manager.get_thread_model(agent_id, thread_id) or ""
    if not model and manager is not None and agent_id:
        with suppress(Exception):
            row = manager.get_row(agent_id)
            if row is not None:
                model = (row.default_model or "").strip()
    log_turn_failure(
        "model_retry",
        detail=exception_display_message(exc),
        agent_id=agent_id,
        thread_id=thread_id,
        model=model,
        exc=exc,
        level=logging.ERROR,
    )
    METRICS.inc("stream_errors_total")
    return model_retry_failure_prompt(exc, "en")


# ACP host shims: overlap-safe permission queue, stable tool titles, and
# native-looking file-edit cards for managed runner streams.
install_acp_permission_queue()
install_acp_tool_titles()
install_acp_file_edits()

# Bounded parallelism for awaited provider/active-model reload batches.
_PROVIDER_RELOAD_CONCURRENCY = 6
# One hung remote backend must not block ``ydsz-worker run`` from serving HTTP.
_AGENT_BOOT_START_TIMEOUT = 60.0

_AGENT_STATES_NEEDING_MODEL_RELOAD = frozenset({"failed", "created"})


def _canonicalize_model_ref_for_grants(repos: Any, model_ref: str | None) -> str | None:
    """Normalize provider prefix casing against stored ProviderRow.name when exact lookup misses."""
    ref = (model_ref or "").strip()
    if not ref or "/" not in ref:
        return ref or None
    provider_name, _, model_id = ref.partition("/")
    provider_repo = getattr(repos, "provider_repo", None)
    if provider_repo is None:
        return ref
    get_by_name = getattr(provider_repo, "get_by_name", None)
    if callable(get_by_name) and get_by_name(provider_name) is not None:
        return ref
    list_all = getattr(provider_repo, "list_all", None)
    if callable(list_all):
        rows = list_all()
        if isinstance(rows, list):
            lowered = provider_name.lower()
            for row in rows:
                rname = getattr(row, "name", None)
                if isinstance(rname, str) and rname.lower() == lowered:
                    return f"{rname}/{model_id}"
    return ref


def skills_disabled_set(cfg: dict[str, Any]) -> set[str]:
    """Return the set of disabled skill slugs from agent config.

    Opt-in built-ins count as disabled until the agent's ``skills_enabled`` lists them.
    """
    from ydsz.infra.agents.builtin_skills import effective_skills_disabled

    return effective_skills_disabled(cfg)


def tools_disabled_set(cfg: dict[str, Any]) -> set[str]:
    """Return disabled built-in tool names from agent config (critical stripped)."""
    from ydsz.infra.agents.settings.tool_catalog import tools_disabled_set as _tools_disabled_set

    return _tools_disabled_set(cfg)


def skill_package_ids_list(cfg: dict[str, Any]) -> list[str]:
    """Return non-empty skill package ids from agent config."""
    raw = cfg.get("skill_package_ids")
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw if str(item).strip()]


async def _fill_missing_subagent_colors(agent: Any, rows: list[dict[str, Any]]) -> None:
    """Copy ``color`` from workspace frontmatter when harness omitted it."""
    missing = [row for row in rows if not str(row.get("color") or "").strip() and row.get("path")]
    if not missing:
        return
    workspace = getattr(agent, "workspace", None)
    aread = getattr(workspace, "aread_text", None)
    if not callable(aread):
        return
    from ydsz.infra.utils.frontmatter import parse_frontmatter

    for row in missing:
        path = str(row.get("path") or "")
        try:
            text = await aread(path)
        except (OSError, TypeError, ValueError):
            continue
        if not isinstance(text, str) or not text:
            continue
        meta, _body = parse_frontmatter(text)
        color = str(meta.get("color") or "").strip()
        if color:
            row["color"] = color


# ---------------------------------------------------------------------------
# AgentManager
# ---------------------------------------------------------------------------


class AgentManager:
    """Process-wide singleton: owns harness HarnessAgentManager + all HarnessAgent instances.

    On boot, loads all enabled agents from the DB and registers them with the
    harness HarnessAgentManager. Provides CRUD that stays in sync between DB and runtime.

    Row data is always read directly from the DB — no in-process row cache —
    so callers always see the latest persisted state.

    Public surface (by concern):
      - Lifecycle: boot / shutdown, start / stop individual agents
      - CRUD: create / update / delete
      - Reads: get_row, list_*, get_config, resolve_user_agent
      - Runtime: get_agent, stream / call / HITL / thread model
      - Hot-reload: reload*, on_provider_changed, reload_ydsz_harnesss
      - Connectors: reload_connectors*, prepare_chat_mcp
      - Settings stores: langfuse, security, acp_settings, tool_guard_rules, providers
    """

    # ------------------------------------------------------------------
    # Lifecycle — construction, wiring, boot / shutdown
    # ------------------------------------------------------------------

    def __init__(
        self,
        *,
        repos: RepoBundle,
        paths: PathLayout,
        config: YdszConfig | None = None,
        expert_catalog: ExpertCatalog | None = None,
        plugin_manager: PluginManager | None = None,
    ) -> None:
        self._repos = repos
        self._paths = paths
        from ydsz.config import YdszConfig as _YdszConfig  # noqa: PLC0415

        self._config = config or _YdszConfig()
        self._expert_catalog = expert_catalog
        self._plugin_manager = plugin_manager
        self._cron_manager: CronManager | None = None
        self._proactive_scheduler: ProactiveCareScheduler | None = None
        self._team_processor: Any | None = None
        self._hitl_session_store: HitlSessionPolicyStore | None = None
        from ydsz.infra.agents.teams import TeamJobTracker, TeamService

        self._team_jobs = TeamJobTracker()
        self._teams = TeamService(
            repos,
            self._team_jobs,
            workspace_for=self.workspace_for_agent,
        )
        self._harness_manager: HarnessAgentManager | None = None
        self.memory_slim = MemorySlimCoordinator(self)
        self._lock = asyncio.Lock()
        # Serialize start/reload per agent so parallel provider reloads cannot
        # double-register the same harness id ("already exists in the registry").
        self._agent_lifecycle_locks: dict[str, asyncio.Lock] = {}
        # Serialize harness execution per thread. Dashboard turns are queued by
        # the channel debounce lock, but POST /chat/hitl/resume (and cron)
        # drive the same checkpoint without it — two concurrent executions on
        # one thread interleave LangGraph checkpoint writes.
        self._thread_execution_locks: dict[tuple[str, str], asyncio.Lock] = {}
        self._active_invocations: dict[str, int] = {}
        # Background workspace archives of CubeSandbox turns (one task per agent).
        self._archive_tasks: dict[str, asyncio.Task[None]] = {}
        self._archive_dirty: set[str] = set()
        self._invocation_waiters: dict[str, int] = {}
        self._history_backfills: dict[str, asyncio.Event] = {}
        # Agents whose SQLite file should be rebuilt once they are idle.
        self._reclaim_pending: set[str] = set()
        self._reclaim_holds: dict[str, asyncio.Event] = {}
        self._reclaim_task: asyncio.Task[None] | None = None
        self._reclaim_wake: asyncio.Event | None = None
        self._reload_dirty: set[str] = set()
        self._reload_worker_running: dict[str, bool] = {}
        self._bootstrap_graph_refresh_pending: set[str] = set()
        # Completion latch set by the bootstrap callback. Do not cache False:
        # the middleware can complete between dashboard polls.
        self._bootstrap_known: dict[str, bool] = {}
        # Chat user id used to resolve connectors when agent.user_id is NULL (shared agents).
        self._connector_user_override: dict[str, int] = {}
        self._langfuse = LangfuseSettingsStore(
            settings_repo=repos.settings_repo,
            secret_repo=repos.secret_repo,
        )
        self._cls_observability = ClsObservabilitySettingsStore(
            settings_repo=repos.settings_repo,
            secret_repo=repos.secret_repo,
        )
        self._decision = DecisionSettingsStore(
            settings_repo=repos.settings_repo,
            secret_repo=repos.secret_repo,
        )
        self._media_generation = MediaGenerationSettingsStore(
            settings_repo=repos.settings_repo,
            secret_repo=repos.secret_repo,
        )
        self._security = SecuritySettingsStore(settings_repo=repos.settings_repo)
        self._acp_settings = ACPSettingsStore(
            settings_repo=repos.settings_repo,
            agents_repo=repos.agent_repo,
        )
        self._tool_guard_rules = ToolGuardRulesStore(paths=paths)
        self._providers = ProviderStore(
            provider_repo=repos.provider_repo,
        )
        self._model_health = ModelHealthRegistry()
        self._connector_svc = ConnectorService(
            repo=repos.connector_repo,
            secret_repo=repos.secret_repo,
            settings_repo=repos.settings_repo,
            config=self._config,
        )
        # User-scoped custom MCP tools: (user_id, server_name, fingerprint) -> tools
        self._mcp_tool_cache: dict[tuple[int, str, str], list[Any]] = {}
        self._mcp_tool_cache_locks: dict[tuple[int, str], asyncio.Lock] = {}
        self._mcp_tool_cache_guard = asyncio.Lock()
        # Sanitized plugin tool name → original label (per agent, rebuilt on reload).
        self._plugin_tool_labels: dict[str, dict[str, str]] = {}

    def replace_persistence(self, repos: RepoBundle, config: YdszConfig) -> None:
        """Retarget repos/config and rebuild settings stores after control-plane rebind."""
        self._repos = repos
        self._config = config
        self._langfuse = LangfuseSettingsStore(
            settings_repo=repos.settings_repo,
            secret_repo=repos.secret_repo,
        )
        self._cls_observability = ClsObservabilitySettingsStore(
            settings_repo=repos.settings_repo,
            secret_repo=repos.secret_repo,
        )
        self._decision = DecisionSettingsStore(
            settings_repo=repos.settings_repo,
            secret_repo=repos.secret_repo,
        )
        self._media_generation = MediaGenerationSettingsStore(
            settings_repo=repos.settings_repo,
            secret_repo=repos.secret_repo,
        )
        self._security = SecuritySettingsStore(settings_repo=repos.settings_repo)
        self._acp_settings = ACPSettingsStore(
            settings_repo=repos.settings_repo,
            agents_repo=repos.agent_repo,
        )
        self._providers = ProviderStore(provider_repo=repos.provider_repo)
        self._connector_svc = ConnectorService(
            repo=repos.connector_repo,
            secret_repo=repos.secret_repo,
            settings_repo=repos.settings_repo,
            config=self._config,
        )

    def set_cron_manager(self, cron_manager: CronManager) -> None:
        """Attach the process-wide CronManager (must be set before boot())."""
        self._cron_manager = cron_manager

    def set_proactive_scheduler(self, scheduler: ProactiveCareScheduler) -> None:
        """Attach the process-wide proactive-care scheduler (optional; used after create/delete)."""
        self._proactive_scheduler = scheduler

    def set_team_processor(self, team_processor: Any | None) -> None:
        """Attach harness TeamProcessor (GlobalProcessor); required before boot()."""
        self._team_processor = team_processor
        if self._harness_manager is not None:
            self._install_team_host_dispatch()

    def set_hitl_session_store(self, store: HitlSessionPolicyStore | None) -> None:
        """Attach the thread-scoped HITL bypass store (set before boot())."""
        self._hitl_session_store = store

    @property
    def teams(self) -> Any:
        return self._teams

    async def boot(self) -> None:
        self._tool_guard_rules.ensure_seeded()
        providers = self._providers.build_harness_configs()
        self._harness_manager = HarnessAgentManager(
            providers=providers,
            langfuse=self._resolve_observability_harness_config(),
            team_processor=self._team_processor,
            file_logging=False,
        )
        if self._harness_manager is not None:
            self._harness_manager.team.bind_peer_enrich(self._refresh_peer_entry)
            proc = self._team_processor
            if proc is not None:
                prepare = getattr(proc, "prepare_peer_session", None)
                after = getattr(proc, "record_peer_turn", None)
                if prepare is not None or after is not None:
                    self._harness_manager.team.bind_peer_session(prepare=prepare, after=after)
            self._install_team_host_dispatch()
            from ydsz.infra.agents.teams.team_manager import (  # noqa: PLC0415
                wire_shared_member_peers,
            )

            wire_shared_member_peers(
                self._harness_manager.team,
                load_agent=self.get_row,
                load_user=self._repos.user_repo.get,
            )
            self._harness_manager.set_security_policy(self._security.harness_policy())

        rows = self._repos.agent_repo.list_all(include_disabled=False)
        for row in rows:
            if row.last_state == "stopped":
                continue
            try:
                await asyncio.wait_for(
                    self._start_agent(row),
                    timeout=_AGENT_BOOT_START_TIMEOUT,
                )
            except TimeoutError:
                if self._ydsz_harness_or_none(row.agent_id) is not None:
                    self._repos.agent_repo.set_state(row.agent_id, "running", error=None)
                    logger.warning(
                        "Agent %s start exceeded %.0fs but is already registered",
                        row.agent_id,
                        _AGENT_BOOT_START_TIMEOUT,
                    )
                    continue
                logger.error(
                    "Agent %s start timed out after %.0fs; continuing boot",
                    row.agent_id,
                    _AGENT_BOOT_START_TIMEOUT,
                )
                self._repos.agent_repo.set_state(
                    row.agent_id,
                    "failed",
                    error=AGENT_START_TIMEOUT,
                )

    async def shutdown(self) -> None:
        self._reclaim_pending.clear()
        reclaim_task = self._reclaim_task
        self._reclaim_task = None
        if reclaim_task is not None and not reclaim_task.done():
            reclaim_task.cancel()
            with suppress(asyncio.CancelledError):
                await reclaim_task
        await self.memory_slim.close()
        async with self._lock:
            if self._harness_manager:
                try:
                    # Drain SQLite workers before the owning event loop can close.
                    await self._harness_manager.aclose()
                except Exception:
                    logger.exception("harness_manager.aclose() failed")
                self._harness_manager = None

    # ------------------------------------------------------------------
    # Exposed stores & paths (read-only accessors)
    # ------------------------------------------------------------------

    @property
    def providers(self) -> ProviderStore:
        return self._providers

    @property
    def security(self) -> SecuritySettingsStore:
        return self._security

    @property
    def acp_settings(self) -> ACPSettingsStore:
        return self._acp_settings

    @property
    def tool_guard_rules(self) -> ToolGuardRulesStore:
        return self._tool_guard_rules

    @property
    def langfuse(self) -> LangfuseSettingsStore:
        return self._langfuse

    @property
    def cls_observability(self) -> ClsObservabilitySettingsStore:
        return self._cls_observability

    def active_observability_backend(self) -> str:
        """Return which tracing backend is currently active: cls | langfuse | cls_env | none."""
        if self._cls_observability.load().configured:
            return "cls"
        if self._langfuse.load().configured:
            return "langfuse"
        if env_cls_enabled():
            return "cls_env"
        return "none"

    def effective_cls_settings(self) -> tuple[str, ClsObservabilitySettings]:
        backend = self.active_observability_backend()
        if backend == "cls_env":
            return backend, env_cls_settings()
        return backend, self._cls_observability.load()

    async def test_effective_cls_connection(self, locale: str) -> dict[str, Any]:
        backend, cfg = self.effective_cls_settings()
        if not cfg.can_probe:
            key = "environment_incomplete" if backend == "cls_env" else "saved_incomplete"
            from ydsz.i18n import tr

            return {
                "ok": False,
                "api_ok": None,
                "otlp_ok": None,
                "error": tr(f"cls_cli.{key}", locale),
            }
        if backend == "cls_env":
            return await probe_env_cls_connection(cfg)
        return await self._cls_observability.test_connection()

    def _resolve_observability_harness_config(self) -> Any | None:
        cls_cfg = self._cls_observability.harness_config()
        if cls_cfg is not None:
            return cls_cfg
        if self._langfuse.load().configured:
            return self._langfuse.harness_config()
        env_cfg = env_cls_harness_config()
        if env_cfg is not None:
            return env_cfg
        return self._langfuse.harness_config()

    def _sync_observability_to_harness(self) -> None:
        if self._harness_manager is not None:
            self._harness_manager.set_langfuse(self._resolve_observability_harness_config())

    @property
    def decision(self) -> DecisionSettingsStore:
        return self._decision

    @property
    def media_generation(self) -> MediaGenerationSettingsStore:
        return self._media_generation

    @property
    def paths(self) -> PathLayout:
        return self._paths

    @property
    def harness_manager(self) -> HarnessAgentManager | None:
        return self._harness_manager

    @property
    def ydsz_config(self) -> YdszConfig:
        return self._config

    # ------------------------------------------------------------------
    # CRUD — persist agent rows and sync harness runtime
    # ------------------------------------------------------------------

    async def create(
        self,
        spec: AgentCreateSpec,
        *,
        defer_bootstrap: bool = False,
        workspace_initializer: Callable[[AgentRow, Any], Awaitable[None]] | None = None,
    ) -> AgentRow:
        """Create a new agent, persist to DB, and register with harness."""
        async with self._lock:
            self._assert_agent_name_available(spec.user_id, spec.name)
            if spec.agent_id:
                validate_custom_agent_id(spec.agent_id)
                if self._repos.agent_repo.get(spec.agent_id) is not None:
                    raise YdszError(
                        ErrorCode.AGENT_ID_TAKEN,
                        f"agent_id {spec.agent_id!r} already exists",
                    )
                agent_id = spec.agent_id
            else:
                for _ in range(16):
                    agent_id = new_short_id()
                    if self._repos.agent_repo.get(agent_id) is None:
                        break
                else:
                    raise RuntimeError("failed to allocate unique agent_id")
            config = merge_agent_runtime_values(
                spec.config,
                spec.runtime_config,
            )
            if spec.persona_mbti:
                config["persona"] = spec.persona_mbti.upper()
            kind = spec.kind if spec.kind in {"expert", "team", "managed"} else "expert"
            if kind == "managed":
                from ydsz.infra.agents.managed import (  # noqa: PLC0415
                    apply_managed_backend,
                    managed_default_workspace,
                    pin_managed_runtime,
                    require_managed_fields,
                )

                apply_managed_backend(config)
                pin_managed_runtime(config)
                raw_workspace = config.get("workspace_dir")
                if spec.user_id is None and (
                    not isinstance(raw_workspace, str) or not raw_workspace.strip()
                ):
                    config["workspace_dir"] = managed_default_workspace(agent_id)
                runner_raw = config.get("managed_runner")
                if not isinstance(runner_raw, str) or not runner_raw.strip():
                    require_managed_fields(config)
            from ydsz.infra.agents.workspace.dir import (  # noqa: PLC0415
                DEFAULT_SYSTEM_FILES_PATH,
                seed_workspace_dir_on_create,
            )
            from ydsz.infra.users.resource_policy import (
                apply_default_backend_type,
                assert_agent_quota_available,
                raise_if_backend_outside_user_root,
                raise_if_backend_types_disallowed,
            )

            def _named_kind(name: str) -> str | None:
                backend_row = self._repos.storage_backend_repo.get_by_name(name)
                return getattr(backend_row, "kind", None) if backend_row is not None else None

            if spec.user_id is not None:
                if kind == "expert":
                    assert_agent_quota_available(
                        self._repos.user_policy_repo,
                        self._repos.agent_repo,
                        spec.user_id,
                    )
                    apply_default_backend_type(self._repos.user_policy_repo, spec.user_id, config)
                raise_if_backend_outside_user_root(
                    self._repos.user_policy_repo,
                    spec.user_id,
                    config.get("backend"),
                )
                self._assert_named_storage_backends(spec.user_id, config.get("backend"))
                raise_if_backend_types_disallowed(
                    self._repos.user_policy_repo,
                    spec.user_id,
                    config.get("backend"),
                    named_kind=_named_kind,
                )
                self._assert_model_ref(spec.user_id, spec.default_model)

            # Create-time: user-assigned workspace_dir wins; otherwise default+encode.
            # After insert, resolve_workspace_dir reads the DB value as source of truth.
            seed_workspace_dir_on_create(config, paths=self._paths, agent_id=agent_id)
            if kind == "managed":
                from ydsz.infra.agents.managed import require_managed_fields  # noqa: PLC0415

                require_managed_fields(config)
            # ``system_files_path`` is an internal layout control and must not
            # be user-configurable. New agents always use the default prefix.
            config.pop("system_files_path", None)
            config["system_files_path"] = DEFAULT_SYSTEM_FILES_PATH
            if kind == "managed":
                from ydsz.infra.agents.managed import managed_project_root  # noqa: PLC0415

                runner = config.get("managed_runner")
                if isinstance(runner, str) and runner.strip():
                    config["system_files_path"] = managed_project_root(runner)
            if spec.is_shared and spec.kind == "team":
                raise YdszError(
                    ErrorCode.TEAM_NOT_SHAREABLE,
                    "teams cannot be shared",
                )
            profile = extract_profile_from_config(config)
            config = strip_profile_config(config)
            package_ids_json = (
                dump_id_list(spec.skill_package_ids)
                if spec.skill_package_ids is not None
                else profile.get("skill_package_ids")
            )
            knowledge_ids_json = (
                dump_id_list(spec.knowledge_base_ids)
                if spec.knowledge_base_ids is not None
                else profile.get("knowledge_base_ids")
            )
            if spec.kind == "team":
                mcp_servers_json: str | None = dump_id_list([])
            elif spec.mcp_servers is not None:
                mcp_servers_json = dump_id_list(spec.mcp_servers)
            else:
                raw_mcp = profile.get("mcp_servers")
                mcp_servers_json = raw_mcp if isinstance(raw_mcp, str) else None
            # Ensure every agent is born with an icon_url + color so the team
            # dispatch layer can see it. CLI-created agents (``ydsz-worker
            # agent create``) skip the Dashboard profile path, leaving both
            # NULL — which silently hides the agent from ``agent_list``.
            from ydsz.infra.agents.experts.catalog import (
                _DEFAULT_AGENT_COLOR,
                _pick_default_avatar_url,
            )

            default_icon_url = _pick_default_avatar_url(agent_id)
            if spec.user_id is not None and package_ids_json:
                raw_pkg_ids = json.loads(package_ids_json)
                if isinstance(raw_pkg_ids, list):
                    self._assert_skill_packages_visible(
                        spec.user_id, [str(x) for x in raw_pkg_ids]
                    )
            self._repos.agent_repo.create(
                agent_id=agent_id,
                user_id=spec.user_id,
                name=spec.name,
                description=spec.description,
                persona_mbti=spec.persona_mbti,
                default_model=spec.default_model,
                system_prompt=spec.system_prompt,
                config_json=json.dumps(config) if config else None,
                icon=spec.icon,
                template_name=spec.template_name or profile.get("template_name"),
                color=spec.color or profile.get("color") or _DEFAULT_AGENT_COLOR,
                icon_name=spec.icon_name or profile.get("icon_name"),
                icon_url=spec.icon_url or profile.get("icon_url") or default_icon_url,
                skill_package_ids=package_ids_json,
                published_expert_id=spec.published_expert_id or profile.get("published_expert_id"),
                welcome_message=(
                    spec.welcome_message
                    if spec.welcome_message is not None
                    else profile.get("welcome_message")
                ),
                knowledge_base_ids=knowledge_ids_json,
                mcp_servers=mcp_servers_json,
                kind=kind,
            )
            row = self._repos.agent_repo.get(agent_id)
            assert row is not None
            if spec.is_shared:
                self._repos.agent_repo.set_shared(agent_id, True)
                row = self._repos.agent_repo.get(agent_id)
                assert row is not None
            if spec.kind == "team":
                from ydsz.infra.agents.teams.service import seed_team_template

                try:
                    workspace = self._backend_workspace_for_row(row)
                    await seed_team_template(
                        workspace,
                        member_ids=list(spec.member_ids or []),
                    )
                except Exception:
                    await self._abort_incomplete_create(agent_id)
                    raise
            elif spec.template_name:
                await self._seed_expert_template(row, spec.template_name)
            if workspace_initializer is not None:
                try:
                    workspace = self._backend_workspace_for_row(row)
                    await workspace_initializer(row, workspace)
                    row = self._repos.agent_repo.get(agent_id)
                    assert row is not None
                except Exception:
                    await self._abort_incomplete_create(agent_id)
                    raise
            if defer_bootstrap:
                self._repos.agent_repo.set_state(agent_id, "starting")
                row = self._repos.agent_repo.get(agent_id)
                assert row is not None
                asyncio.create_task(
                    self._complete_create_bootstrap(row),
                    name=f"bootstrap-agent-{agent_id}",
                )
            else:
                try:
                    agent = await self._start_agent(row, init_workspace=True)
                except Exception:
                    if spec.kind == "team":
                        await self._abort_incomplete_create(agent_id)
                    raise
                if agent is not None and spec.kind == "team":
                    if self._spec_is_opensandbox(self._backend_spec_for_row(row)):
                        from ydsz.infra.agents.teams.service import seed_team_template

                        workspace = self._backend_workspace_for_row(row)
                        await seed_team_template(
                            workspace,
                            member_ids=list(spec.member_ids or []),
                        )
                elif agent is not None and spec.template_name:
                    if self._spec_is_opensandbox(self._backend_spec_for_row(row)):
                        await self._seed_expert_template(row, spec.template_name)
                    reload = getattr(agent, "reload_subagents", None)
                    if callable(reload):
                        await asyncio.to_thread(reload)
            self._repos.audit_repo.write(
                actor=ACTOR_SYSTEM, action="agent.create", target=agent_id, payload=spec.name
            )
            if self._proactive_scheduler is not None:
                self._proactive_scheduler.ensure_scheduled(agent_id)
            return row

    async def _abort_incomplete_create(self, agent_id: str) -> None:
        """Best-effort rollback after a failed create. Caller holds ``_lock``."""
        try:
            if self._harness_manager is not None:
                await self._harness_manager.aremove_agent(agent_id)
        except Exception:
            logger.exception("abort team create: harness remove failed for %s", agent_id)
        try:
            row = self._repos.agent_repo.get(agent_id)
            workspace_dir = self.resolve_workspace_dir(agent_id, persist_if_missing=False)
            if row is not None:
                from ydsz.infra.agents.memory.thread_cleanup import (  # noqa: PLC0415
                    agent_config_from_row,
                    delete_agent_memory_and_checkpoints,
                )

                cfg = agent_config_from_row(row)
                await asyncio.to_thread(
                    delete_agent_memory_and_checkpoints,
                    agent_id=agent_id,
                    thread_ids=self._repos.thread_repo.list_ids_for_agent(agent_id),
                    cfg=cfg,
                    ydsz_config=self._config,
                    workspace_dir=workspace_dir,
                    paths=self._paths,
                )
                from ydsz.infra.agents.workspace.dir import remove_agent_host_dirs  # noqa: PLC0415

                await asyncio.to_thread(
                    remove_agent_host_dirs, cfg, paths=self._paths, agent_id=agent_id
                )
            elif await asyncio.to_thread(workspace_dir.exists):
                await asyncio.to_thread(shutil.rmtree, workspace_dir)
        except OSError:
            logger.exception("abort team create: rmtree failed for %s", agent_id)
        except Exception:
            logger.exception("abort team create: memory purge failed for %s", agent_id)
        try:
            self._repos.agent_repo.delete(agent_id)
        except Exception:
            logger.exception("abort team create: db delete failed for %s", agent_id)

    def _preserve_internal_layout(
        self,
        agent_id: str,
        cfg: dict[str, Any],
        *,
        pin_workspace_dir: bool = False,
    ) -> dict[str, Any]:
        """Keep the internal layout keys that user-facing config updates must not rewrite.

        ``system_files_path`` stays exactly as stored: a legacy agent without it keeps the root
        layout, so a value a client invents is dropped.

        ``pin_workspace_dir`` additionally pins ``workspace_dir`` to the stored value. User-facing
        updates need it — rewriting the directory silently relocates the agent's workspace, so a
        scoped or container agent would resolve to the classic layout and lose sight of its
        skills, sessions and generated files. Internal persists do not: the resolver and the
        create path must still be able to write it.
        """
        out = dict(cfg)
        row = self._repos.agent_repo.get(agent_id)
        current_raw = parse_config_json(row.config_json) if row and row.config_json else {}
        if "system_files_path" in current_raw:
            out["system_files_path"] = current_raw["system_files_path"]
        else:
            out.pop("system_files_path", None)
        if pin_workspace_dir and "workspace_dir" in current_raw:
            out["workspace_dir"] = current_raw["workspace_dir"]
        return out

    async def update(self, agent_id: str, **kwargs: Any) -> AgentRow:
        """Update agent config in DB and reload harness agent in the background."""
        runtime_updates = {
            key: kwargs.pop(key) for key in AGENT_RUNTIME_CONFIG_KEYS if key in kwargs
        }
        if runtime_updates:
            raw_config = kwargs.get("config_json")
            if raw_config is None:
                current_row = self._repos.agent_repo.get(agent_id)
                if current_row is None:
                    raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
                raw_config = current_row.config_json
            try:
                parsed_config = json.loads(raw_config or "{}")
            except (json.JSONDecodeError, TypeError):
                parsed_config = {}
            if not isinstance(parsed_config, dict):
                parsed_config = {}
            kwargs["config_json"] = json.dumps(
                merge_agent_runtime_values(parsed_config, runtime_updates),
            )
        if "config_json" in kwargs:
            parsed_profile_cfg = parse_config_json(
                kwargs["config_json"] if isinstance(kwargs["config_json"], str) else None
            )
            parsed_profile_cfg = self._preserve_internal_layout(
                agent_id, parsed_profile_cfg, pin_workspace_dir=True
            )
            owner_row = self._repos.agent_repo.get(agent_id)
            if owner_row is not None and getattr(owner_row, "kind", None) == "managed":
                from ydsz.infra.agents.managed import preserve_managed_config  # noqa: PLC0415

                previous_cfg = parse_config_json(owner_row.config_json) if owner_row is not None else {}
                preserve_managed_config(parsed_profile_cfg, previous_cfg)
            if owner_row is not None and owner_row.user_id is not None:
                from ydsz.infra.users.resource_policy import raise_if_backend_outside_user_root

                raise_if_backend_outside_user_root(
                    self._repos.user_policy_repo,
                    owner_row.user_id,
                    parsed_profile_cfg.get("backend"),
                )
                self._assert_named_storage_backends(
                    owner_row.user_id, parsed_profile_cfg.get("backend")
                )
            lifted = extract_profile_from_config(parsed_profile_cfg)
            kwargs["config_json"] = dumps_config(parsed_profile_cfg)
            for key, value in lifted.items():
                kwargs.setdefault(key, value)
        if "default_model" in kwargs:
            model_owner = self._repos.agent_repo.get(agent_id)
            if model_owner is not None and model_owner.user_id is not None:
                self._assert_model_ref(model_owner.user_id, kwargs.get("default_model"))
        new_name = kwargs.get("name")
        if isinstance(new_name, str):
            row = self._repos.agent_repo.get(agent_id)
            if row is None:
                raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
            if new_name != row.name:
                self._assert_agent_name_available(
                    row.user_id,
                    new_name,
                    exclude_agent_id=agent_id,
                )
        self._repos.agent_repo.update_config(agent_id, **kwargs)
        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
        self._schedule_reload(agent_id)
        return row

    async def set_shared(self, agent_id: str, shared: bool) -> AgentRow:
        """Persist whether other users may access this agent."""
        existing = self._repos.agent_repo.get(agent_id)
        if existing is None:
            raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
        from ydsz.infra.agents.teams import is_team_agent

        if shared and is_team_agent(existing):
            raise YdszError(ErrorCode.TEAM_NOT_SHAREABLE, "teams cannot be shared")
        self._repos.agent_repo.set_shared(agent_id, shared)
        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
        return row

    def set_icon_url(self, agent_id: str, icon_url: str | None) -> AgentRow:
        """Persist display avatar URL without reloading the harness agent."""
        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
        self._repos.agent_repo.update_config(agent_id, icon_url=icon_url)
        updated = self._repos.agent_repo.get(agent_id)
        if updated is None:
            raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
        return updated

    async def delete(self, agent_id: str) -> None:
        """Remove agent from DB, harness runtime, workspace, memory, and checkpoints.

        Checkpoint rows and Postgres memory namespaces are not foreign keys
        of ``agents``. They are deleted before the agent row. If that purge
        fails, the row stays so the delete can be retried.
        """
        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
        self._teams.assert_can_delete_agent(agent_id)
        from ydsz.infra.agents.memory.thread_cleanup import (  # noqa: PLC0415
            agent_config_from_row,
            delete_agent_memory_and_checkpoints,
        )
        from ydsz.infra.agents.teams import is_team_agent

        affected_teams: list[str] = []
        thread_ids = self._repos.thread_repo.list_ids_for_agent(agent_id)
        workspace_dir = self.resolve_workspace_dir(agent_id, persist_if_missing=False)
        cfg = agent_config_from_row(row)
        async with self._lock:
            if not is_team_agent(row):
                try:
                    affected_teams = self._teams.drop_member(agent_id)
                except Exception:
                    logger.exception("failed to drop deleted expert %s from team rosters", agent_id)
            await asyncio.to_thread(self._quiesce_ydsz_memory, agent_id)
            await self._harness_manager.aremove_agent(agent_id)  # type: ignore[union-attr]
            try:
                # ``named`` refs must be expanded before the sandbox is detected.
                backend_spec = self._backend_spec_for_row(row, cfg=cfg)
            except (YdszError, ValueError):
                logger.warning("cannot resolve backend of %s; skip CubeSandbox cleanup", agent_id)
                backend_spec = None
            if (
                self._agent_cube_spec(backend_spec) is not None
                or self._agent_persistent_e2b_compat_spec(backend_spec) is not None
            ):
                prepared = self._prepare_e2b_compat_backend(
                    self._prepare_cube_backend(backend_spec, row), row
                )
                await asyncio.to_thread(
                    destroy_persistent_sandbox,
                    prepared,
                    scopes=("agent",),
                )
        self._bootstrap_known.pop(agent_id, None)
        self._plugin_tool_labels.pop(agent_id, None)
        await asyncio.to_thread(
            delete_agent_memory_and_checkpoints,
            agent_id=agent_id,
            thread_ids=thread_ids,
            cfg=cfg,
            ydsz_config=self._config,
            workspace_dir=workspace_dir,
            paths=self._paths,
        )
        try:
            from ydsz.infra.agents.workspace.dir import remove_agent_host_dirs  # noqa: PLC0415

            await asyncio.to_thread(
                remove_agent_host_dirs, cfg, paths=self._paths, agent_id=agent_id
            )
        except OSError:
            logger.exception("rmtree failed for %s; agent removed from DB anyway", workspace_dir)
        self._repos.agent_repo.delete(agent_id)
        from ydsz.infra.users.groups import RESOURCE_EXPERT, GroupAccess  # noqa: PLC0415

        GroupAccess(self._repos).clear(RESOURCE_EXPERT, agent_id)
        if self._proactive_scheduler is not None:
            self._proactive_scheduler.cancel(agent_id)
        self._repos.audit_repo.write(actor=ACTOR_SYSTEM, action="agent.delete", target=agent_id)
        for team_id in affected_teams:
            try:
                await self.reload(team_id)
            except Exception:
                logger.exception("failed to reload team %s after dropping %s", team_id, agent_id)

    async def start(self, agent_id: str) -> None:
        """Load agent into harness runtime (no-op config merge)."""
        import time  # noqa: PLC0415

        from ydsz.infra.metrics import METRICS  # noqa: PLC0415

        started = time.monotonic()
        async with self._lock:
            row = self._repos.agent_repo.get(agent_id)
            if row is None:
                raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
            await self._start_agent(row, init_workspace=False)
            METRICS.observe("agent_start_ms", int((time.monotonic() - started) * 1000))

    def _lifecycle_lock_for(self, agent_id: str) -> asyncio.Lock:
        lock = self._agent_lifecycle_locks.get(agent_id)
        if lock is None:
            lock = asyncio.Lock()
            self._agent_lifecycle_locks[agent_id] = lock
        return lock

    def _thread_execution_lock(self, agent_id: str, thread_id: str) -> asyncio.Lock:
        key = (agent_id, thread_id)
        lock = self._thread_execution_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._thread_execution_locks[key] = lock
        return lock

    @staticmethod
    def _is_already_registered_error(exc: BaseException) -> bool:
        return "already exists in the registry" in str(exc)

    def _ydsz_harness_or_none(self, agent_id: str) -> HarnessAgent | None:
        if self._harness_manager is None:
            return None
        try:
            return self._harness_manager.get_agent(agent_id).agent
        except KeyError:
            return None

    async def stop(self, agent_id: str) -> None:
        """Unload agent from harness runtime and persist ``last_state=stopped``."""
        async with self._lock:
            row = self._repos.agent_repo.get(agent_id)
            if row is None:
                raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
            async with self._lifecycle_lock_for(agent_id):
                await asyncio.to_thread(self._quiesce_ydsz_memory, agent_id)
                await self._harness_manager.aremove_agent(agent_id)  # type: ignore[union-attr]
                self._bootstrap_known.pop(agent_id, None)
                self._repos.agent_repo.set_state(agent_id, "stopped", error=None)

    def _quiesce_ydsz_memory(self, agent_id: str) -> None:
        """Stop memory GC before the harness closes the SQLite backend.

        ``ydsz-memory`` runs lifecycle GC on a daemon thread. Closing the
        store while ``list_candidates`` is in flight segfaults (Linux live CI
        and Windows unit tests with a real HarnessAgentManager).
        """
        hm = self._harness_manager
        if hm is None:
            return
        try:
            entry = hm.get_agent(agent_id)
        except KeyError:
            return
        agent = getattr(entry, "agent", entry)
        runtime = getattr(agent, "_memory_runtime", None)
        mw = getattr(runtime, "_middleware", None) if runtime is not None else None
        if mw is None:
            return
        shutdown = getattr(mw, "shutdown", None)
        if callable(shutdown):
            with suppress(Exception):
                shutdown()
        self._wait_memory_maintenance_idle(mw)

    async def restore_memory_store(
        self, agent_id: str, memory: Any, operation: Callable[[], dict[str, Any]], *, locale: str
    ) -> dict[str, Any]:
        """Drain and recreate only this expert; caller owns its turn reservation."""
        from ydsz_harness.memory.store import shared_memory_store

        from ydsz.i18n import tr

        assert self._harness_manager is not None
        async with self._lifecycle_lock_for(agent_id):
            agent = self.get_agent(agent_id)
            runtime = agent._memory_runtime
            if runtime.memory is not memory:
                raise ValueError(tr("memory_storage.restore_changed", locale))
            key = runtime._memory_key
            if key is not None and shared_memory_store().refs(key) != 1:
                raise ValueError(tr("memory_storage.shared_sqlite", locale))
            mw = runtime._middleware
            pause_background = getattr(mw, "pause_background", None)
            if not callable(pause_background):
                raise ValueError(tr("memory_storage.incompatible", locale))
            pause = pause_background(timeout=120)
            draining = asyncio.create_task(asyncio.to_thread(pause.__enter__))
            try:
                await asyncio.shield(draining)
            except asyncio.CancelledError:
                await draining
                await asyncio.to_thread(pause.__exit__, None, None, None)
                raise
            removed = False
            try:
                row = self.get_row(agent_id)
                if row is None:
                    raise ValueError(tr("memory_storage.restore_changed", locale))
                cfg, metadata, tags, user_display = self._agent_runtime_bundle(row)
                removed = True
                await self._harness_manager.aremove_agent(agent_id)
                if runtime.memory is not None or (
                    key is not None and shared_memory_store().peek(key) is not None
                ):
                    raise ValueError(tr("memory_storage.restore_changed", locale))
                worker = asyncio.create_task(asyncio.to_thread(operation))
                try:
                    return await asyncio.shield(worker)
                except asyncio.CancelledError:
                    await worker
                    raise
            finally:
                try:
                    if removed:
                        try:
                            assert row is not None
                            entry = await self._harness_manager.acreate_agent(
                                cfg,
                                agent_id=agent_id,
                                metadata=metadata,
                                tags=tags,
                                init_workspace=False,
                            )
                            await self._post_start_agent(
                                row, entry.agent, cfg, user_display=user_display
                            )
                            self._repos.agent_repo.set_state(agent_id, "running", error=None)
                        except Exception as exc:
                            self._repos.agent_repo.set_state(
                                agent_id, "failed", error=format_agent_start_error(exc)
                            )
                            raise ValueError(
                                tr("memory_storage.restore_reload_failed", locale)
                            ) from exc
                finally:
                    await asyncio.to_thread(pause.__exit__, None, None, None)

    @staticmethod
    def _wait_memory_maintenance_idle(mw: object, *, timeout: float = 5.0) -> None:
        deadline = time.monotonic() + timeout
        lock = getattr(mw, "_maintenance_running", None)
        while time.monotonic() < deadline:
            named_busy = any(
                thread.is_alive() and thread.name == "hm-maintenance"
                for thread in threading.enumerate()
            )
            lock_busy = isinstance(lock, type(threading.Lock())) and lock.locked()
            if not named_busy and not lock_busy:
                return
            time.sleep(0.05)
        if isinstance(lock, type(threading.Lock())):
            acquired = lock.acquire(timeout=max(0.0, deadline - time.monotonic()))
            if acquired:
                lock.release()

    # ------------------------------------------------------------------
    # Row & config reads — DB lookups, no harness required
    # ------------------------------------------------------------------

    def get_row(self, agent_id: str) -> AgentRow | None:
        """Look up an agent row by its public agent_id (ULID). Returns None if absent."""
        return self._repos.agent_repo.get(agent_id)

    @property
    def connector_service(self) -> Any:
        """The connector service agents load MCP specs from."""
        return self._connector_svc

    def workspace_for_agent(self, agent_id: str) -> Any | None:
        """Return the agent's :class:`BackendWorkspace`.

        Reuses the live harness agent's workspace when the agent is running;
        only falls back to building a fresh backend from the row's spec when
        no live handle exists (agent stopped, failed, or harness not booted).
        """
        row = self.get_row(agent_id)
        if row is None:
            return None
        if self._harness_manager is not None:
            try:
                return self._harness_manager.get_agent(agent_id).agent.workspace
            except KeyError:
                pass
        return self._backend_workspace_for_row(row)

    async def save_manual_memory_document(self, agent_id: str, filename: str, content: str) -> None:
        """Serialize owner edits with document review and lifecycle changes."""
        if filename not in {"USER.md", "MEMORY.md"}:
            raise ValueError("Unsupported manual memory document")
        async with self._lifecycle_lock_for(agent_id):
            workspace = await asyncio.to_thread(self.workspace_for_agent, agent_id)
            if workspace is None:
                raise self._unavailable_error(agent_id)
            await workspace.awrite_text(filename, content, force=True)

    async def review_manual_memory_documents(self, agent_id: str) -> dict[str, Any]:
        """Review current files, including for stopped agents, without changing session snapshots."""
        async with self._lifecycle_lock_for(agent_id):
            if self.memory_slim.busy and self.memory_slim.status(agent_id) is not None:
                raise YdszError.localized(ErrorCode.AGENT_BUSY)
            workspace = await asyncio.to_thread(self.workspace_for_agent, agent_id)
            if workspace is None:
                raise self._unavailable_error(agent_id)
            documents = {}
            for filename in ("USER.md", "MEMORY.md"):
                data = await workspace.adownload_bytes(filename)
                documents[filename] = data.decode("utf-8") if data is not None else ""

            def run() -> dict[str, Any]:
                from ydsz_harness.llm.factory import ChatModelFactory
                from ydsz_harness.memory.runtime import MemoryRuntime

                temporary = None
                owned_factory = None
                try:
                    try:
                        service = self.get_agent(agent_id)._memory_runtime.service
                    except YdszError:
                        row = self.get_row(agent_id)
                        if row is None:
                            raise self._unavailable_error(agent_id) from None
                        cfg = self._build_harness_config(row)
                        if not cfg.memory_enabled:
                            return {"status": "disabled"}
                        factory = (
                            self._harness_manager.shared_factory
                            if self._harness_manager is not None
                            else None
                        )
                        if factory is None:
                            factory = owned_factory = ChatModelFactory(
                                cfg.providers, agent_config=cfg
                            )
                        temporary = MemoryRuntime(
                            config=cfg,
                            workspace_path=Path(cfg.workspace_dir),
                            model_factory=factory,
                            workspace=workspace,
                        )
                        service = temporary.service
                    if service is None:
                        return {"status": "disabled"}

                    def current() -> bool:
                        return all(
                            (workspace.download_bytes(name) or b"").decode("utf-8") == body
                            for name, body in documents.items()
                        )

                    return dict(service.reconcile_manual_documents(documents, is_current=current))
                finally:
                    if temporary is not None:
                        temporary.close()
                    if owned_factory is not None:
                        owned_factory.close()

            worker = asyncio.create_task(asyncio.to_thread(run))
            try:
                return await asyncio.shield(worker)
            except asyncio.CancelledError:
                await worker
                raise

    def list_agents(self, user_id: int) -> list[AgentRow]:
        return self._repos.agent_repo.list_by_user(user_id, include_disabled=False)

    def list_rows(self) -> list[AgentRow]:
        """Return all enabled agent rows (all users), sorted by creation time."""
        return self._repos.agent_repo.list_all(include_disabled=False)

    def resolve_user_agent(self, user_id: int, query: str) -> AgentRow | None:
        """Match an agent owned by *user_id* by id suffix, full id, or name."""
        q = query.strip()
        if not q:
            return None
        rows = self.list_agents(user_id)
        ql = q.lower()
        for row in rows:
            if row.agent_id == q or row.agent_id.endswith(q):
                return row
        for row in rows:
            if row.name.lower() == ql:
                return row
        partial = [r for r in rows if ql in r.name.lower()]
        return partial[0] if len(partial) == 1 else None

    def get_config(self, agent_id: str) -> dict[str, Any]:
        """Return harness config for agent_id, overlaying column skill_package_ids."""
        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            return {}
        return self._agent_config_dict(row)

    def persist_harness_config(self, agent_id: str, cfg: dict[str, Any], **extra: Any) -> None:
        """Write harness keys to ``config_json`` and lift leftover profile fields.

        ``dumps_config`` strips profile keys (including ``skill_package_ids``). If those
        still only live in the dict, copy them onto empty columns so a later overlay
        does not drop mounts.
        """
        cfg = self._preserve_internal_layout(agent_id, cfg)
        lifted = extract_profile_from_config(cfg)
        row = self._repos.agent_repo.get(agent_id)
        kwargs: dict[str, Any] = {"config_json": dumps_config(cfg)}
        if row is not None:
            for key, value in lifted.items():
                current = getattr(row, key, None)
                if current is None or (isinstance(current, str) and not str(current).strip()):
                    kwargs[key] = value
        kwargs.update(extra)
        self._repos.agent_repo.update_config(agent_id, **kwargs)

    def resolve_workspace_dir(self, agent_id: str, *, persist_if_missing: bool = True) -> Path:
        """On-disk workspace for Ydsz Worker host FS ops (delete, memory path, …).

        May map agent-facing ``/.ydsz/workspaces/…`` onto scoped ``root_dir``.
        ``_build_harness_config`` parses the persisted string directly from
        config — do not route harness through this host join.
        """
        from ydsz.infra.agents.workspace.dir import (  # noqa: PLC0415
            neutralize_unwritable_local_root,
            resolve_workspace_host_path,
            workspace_dir_from_config,
        )

        cfg = self.get_config(agent_id)
        raw = cfg.get("workspace_dir")
        if isinstance(raw, str) and raw.strip():
            out = workspace_dir_from_config(cfg, paths=self._paths, agent_id=agent_id)
            try:
                intended = resolve_workspace_host_path(raw, cfg)
            except ValueError:
                intended = out
            if persist_if_missing and out.resolve() != intended.resolve():
                logger.warning(
                    "Agent %s: workspace %s is not writable; remapping to %s",
                    agent_id,
                    intended,
                    out,
                )
                new_cfg = neutralize_unwritable_local_root(dict(cfg))
                new_cfg["workspace_dir"] = str(out.resolve())
                if self._repos.agent_repo.get(agent_id) is not None:
                    self.persist_harness_config(agent_id, new_cfg)
            return out

        # Legacy / incomplete row: classic Ydsz Worker layout only (not scoped create default).
        out = self._paths.ensure_agent_workspace(agent_id)
        if persist_if_missing and self._repos.agent_repo.get(agent_id) is not None:
            new_cfg = dict(cfg)
            new_cfg["workspace_dir"] = str(out.resolve())
            self.persist_harness_config(agent_id, new_cfg)
        return out

    def is_bootstrapped(self, agent_id: str) -> bool:
        """Whether onboarding has completed for a running agent."""
        from ydsz.infra.agents.teams import is_team_agent  # noqa: PLC0415

        # Team hosts skip BOOTSTRAP.md; they are ready as soon as the row exists.
        if is_team_agent(self.get_row(agent_id)):
            return True
        try:
            agent = self.get_agent(agent_id)
        except YdszError:
            return False
        if self._bootstrap_known.get(agent_id) is True:
            return True
        try:
            known = agent.is_bootstrapped()
        except YdszError:
            return False
        except Exception:
            logger.warning(
                "bootstrap check failed for agent %s; assuming bootstrapped",
                agent_id,
                exc_info=True,
            )
            return True
        if known:
            self._bootstrap_known[agent_id] = True
        return known

    def find_agents_using_provider(self, provider_name: str) -> list[dict[str, str]]:
        """Return agents referencing *provider_name* in config or default_model."""
        return self._providers.find_agents_using_provider(
            agent_repo=self._repos.agent_repo,
            get_config=self.get_config,
            provider_name=provider_name,
        )

    def find_agents_using_storage_backend(self, backend_name: str) -> list[dict[str, str]]:
        """Return agents whose ``config.backend`` references a storage backend by name."""
        from ydsz.infra.backend.resolver import find_agents_using_storage_backend  # noqa: PLC0415

        return find_agents_using_storage_backend(
            agent_repo=self._repos.agent_repo,
            get_config=self.get_config,
            backend_name=backend_name,
        )

    # ------------------------------------------------------------------
    # Runtime access — live HarnessAgent handle
    # ------------------------------------------------------------------

    def get_agent(self, agent_id: str) -> HarnessAgent:
        """Return the live HarnessAgent for agent_id (ULID).

        Raises:
            AGENT_NOT_FOUND — no such agent row
            AGENT_FAILED — agent exists but last start failed
            AGENT_NOT_RUNNING — agent exists but is not loaded in harness
        """
        if self._harness_manager is None:
            raise self._unavailable_error(agent_id)
        try:
            return self._harness_manager.get_agent(agent_id).agent
        except KeyError:
            raise self._unavailable_error(agent_id) from None

    def _unavailable_error(self, agent_id: str) -> YdszError:
        """Map a missing live harness handle to the right public error code."""
        row = self.get_row(agent_id)
        if row is None:
            return YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
        state = (row.last_state or "").strip().lower()
        if state in ("failed", "error"):
            return YdszError(ErrorCode.AGENT_FAILED, f"agent {agent_id!r} failed to start")
        return YdszError(ErrorCode.AGENT_NOT_RUNNING, f"agent {agent_id!r} not running")

    def assert_agents_deletable(self, agent_ids: Sequence[str]) -> None:
        """Raise when any owned agent has an in-flight team job."""
        for agent_id in agent_ids:
            self._teams.assert_can_delete_agent(agent_id)

    async def delete_thread_checkpoint(self, agent_id: str, thread_id: str) -> None:
        """Delete a thread's conversation data from the checkpoint store.

        Uses the live harness checkpointer when the agent is loaded.
        Otherwise opens the configured SQLite or Postgres memory store
        directly, so a restart does not skip the delete. Raises
        ``CHECKPOINT_DELETE_FAILED`` when persisted data could not be
        removed. Returns normally when the store has nothing for this
        thread. Callers should invoke this *before* removing their own
        thread row, so a failure leaves the thread visible and retryable.
        """
        row = self.get_row(agent_id)
        harness = None
        try:
            harness = self.get_agent(agent_id)
        except YdszError as exc:
            if exc.code == ErrorCode.AGENT_NOT_FOUND or row is None:
                raise
            harness = None
        live_error: Exception | None = None
        if harness is not None:
            adelete = getattr(harness, "adelete_thread", None)
            if adelete is not None:
                try:
                    await adelete(thread_id)
                except YdszError:
                    raise
                except Exception as exc:
                    live_error = exc
        if row is None:
            if live_error is not None:
                raise YdszError(
                    ErrorCode.CHECKPOINT_DELETE_FAILED,
                    f"could not delete conversation data for thread {thread_id!r}",
                ) from live_error
            return
        try:
            await asyncio.to_thread(self._delete_thread_from_store, agent_id, thread_id, row)
        except YdszError:
            if live_error is not None:
                raise YdszError(
                    ErrorCode.CHECKPOINT_DELETE_FAILED,
                    f"could not delete conversation data for thread {thread_id!r}",
                ) from live_error
            raise

    def _delete_thread_from_store(self, agent_id: str, thread_id: str, row: Any) -> None:
        from ydsz.infra.agents.memory.thread_cleanup import (  # noqa: PLC0415
            delete_thread_from_agent_stores,
            workspace_for_agent_row,
        )

        cfg = self._agent_config_dict(row)
        workspace = workspace_for_agent_row(row, paths=self._paths)
        delete_thread_from_agent_stores(
            agent_id=agent_id,
            thread_id=thread_id,
            cfg=cfg,
            ydsz_config=self._config,
            workspace_dir=workspace,
            paths=self._paths,
        )

    def _reclaim_thread_store(self, agent_id: str, thread_id: str, row: Any) -> None:
        if row is None:
            return
        from ydsz.infra.agents.memory.thread_cleanup import (  # noqa: PLC0415
            reclaim_stored_thread,
            workspace_for_agent_row,
        )

        reclaim_stored_thread(
            agent_id=agent_id,
            thread_id=thread_id,
            cfg=self._agent_config_dict(row),
            ydsz_config=self._config,
            workspace_dir=workspace_for_agent_row(row, paths=self._paths),
        )

    def schedule_store_reclaim(self, agent_id: str) -> None:
        """Shrink this agent's database after it is idle.

        Used when a conversation is deleted without compacting now. The
        rebuild runs once no turn is in progress, and again after restart
        if the file still holds a large freelist.
        """
        self._reclaim_pending.add(agent_id)
        self._ensure_reclaim_task()

    def schedule_idle_reclaim_sweep(self) -> None:
        """Queue loaded stores whose freelist is already large enough to compact."""
        try:
            asyncio.get_running_loop().create_task(
                self._sweep_bloated_stores(), name="store-reclaim-sweep"
            )
        except RuntimeError:
            return

    async def compact_agent_database(self, agent_id: str, *, wait_s: float = 60) -> bool:
        """Rebuild the database now. False means it was deferred until idle."""
        deadline = time.monotonic() + wait_s
        while True:
            if self._try_acquire_reclaim(agent_id):
                try:
                    done = await asyncio.to_thread(self._compact_agent_database_sync, agent_id)
                finally:
                    self._release_reclaim(agent_id)
                if done:
                    self._reclaim_pending.discard(agent_id)
                    return True
                self.schedule_store_reclaim(agent_id)
                return False
            if time.monotonic() >= deadline:
                self.schedule_store_reclaim(agent_id)
                return False
            await asyncio.sleep(0.25)

    def _try_acquire_reclaim(self, agent_id: str) -> bool:
        if (
            self.is_agent_active(agent_id)
            or self._invocation_waiters.get(agent_id, 0) > 0
            or agent_id in self._reclaim_holds
            or agent_id in self._history_backfills
        ):
            return False
        self._reclaim_holds[agent_id] = asyncio.Event()
        if self.is_agent_active(agent_id) or self._invocation_waiters.get(agent_id, 0) > 0:
            self._release_reclaim(agent_id)
            return False
        return True

    def _release_reclaim(self, agent_id: str) -> None:
        event = self._reclaim_holds.pop(agent_id, None)
        if event is not None:
            event.set()

    def _ensure_reclaim_task(self) -> None:
        if self._reclaim_wake is None:
            self._reclaim_wake = asyncio.Event()
        self._reclaim_wake.set()
        task = self._reclaim_task
        if task is not None and not task.done():
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._reclaim_task = loop.create_task(self._reclaim_pending_loop(), name="store-reclaim")

    async def _sweep_bloated_stores(self) -> None:
        queued = await asyncio.to_thread(self._queue_bloated_sqlite_stores)
        if queued:
            self._ensure_reclaim_task()

    def _queue_bloated_sqlite_stores(self) -> int:
        from ydsz.infra.agents.memory.thread_cleanup import (  # noqa: PLC0415
            RECLAIM_MIN_FREELIST_BYTES,
            agent_config_from_row,
            agent_sqlite_freelist_bytes,
            workspace_for_agent_row,
        )

        queued = 0
        for row in self._repos.agent_repo.list_all(include_disabled=True):
            try:
                nbytes = agent_sqlite_freelist_bytes(
                    agent_id=row.agent_id,
                    cfg=agent_config_from_row(row),
                    ydsz_config=self._config,
                    workspace_dir=workspace_for_agent_row(row, paths=self._paths),
                    paths=self._paths,
                )
            except Exception:
                logger.warning("freelist scan failed agent=%s", row.agent_id, exc_info=True)
                continue
            if nbytes < RECLAIM_MIN_FREELIST_BYTES:
                continue
            self._reclaim_pending.add(row.agent_id)
            queued += 1
        return queued

    async def _reclaim_pending_loop(self) -> None:
        try:
            while self._reclaim_pending:
                finished_one = False
                for agent_id in list(self._reclaim_pending):
                    if not self._try_acquire_reclaim(agent_id):
                        continue
                    try:
                        done = await asyncio.to_thread(self._compact_agent_database_sync, agent_id)
                    except Exception:
                        logger.warning("idle compact failed agent=%s", agent_id, exc_info=True)
                        done = False
                    finally:
                        self._release_reclaim(agent_id)
                    if done:
                        self._reclaim_pending.discard(agent_id)
                        finished_one = True
                if not self._reclaim_pending:
                    break
                if finished_one:
                    continue
                wake = self._reclaim_wake
                if wake is None:
                    await asyncio.sleep(30)
                    continue
                wake.clear()
                try:
                    await asyncio.wait_for(wake.wait(), timeout=30)
                except TimeoutError:
                    continue
        finally:
            current = asyncio.current_task()
            if self._reclaim_task is current:
                self._reclaim_task = None
            if self._reclaim_pending and (self._reclaim_task is None or self._reclaim_task.done()):
                self._ensure_reclaim_task()

    def _compact_agent_database_sync(self, agent_id: str) -> bool:
        from ydsz.infra.agents.memory.thread_cleanup import (  # noqa: PLC0415
            agent_config_from_row,
            compact_agent_store_file,
            compact_live_sqlite,
            workspace_for_agent_row,
        )

        row = self.get_row(agent_id)
        if row is None:
            return True
        harness = self._ydsz_harness_or_none(agent_id)
        if harness is not None:
            memory = getattr(getattr(harness, "_memory_runtime", None), "memory", None)
            if memory is None:
                return True
            return compact_live_sqlite(memory)
        return compact_agent_store_file(
            agent_id=agent_id,
            cfg=agent_config_from_row(row),
            ydsz_config=self._config,
            workspace_dir=workspace_for_agent_row(row, paths=self._paths),
        )

    # ------------------------------------------------------------------
    # Chat / invoke — stream, call, HITL, thread model overrides
    # ------------------------------------------------------------------

    def is_agent_active(self, agent_id: str) -> bool:
        """Whether the agent is currently executing a user-visible invocation."""
        return self._active_invocations.get(agent_id, 0) > 0

    def try_begin_history_backfill(self, agent_id: str) -> bool:
        """Reserve an idle agent for one history backfill without racing a new turn."""
        if (
            self.is_agent_active(agent_id)
            or self._invocation_waiters.get(agent_id, 0) > 0
            or agent_id in self._history_backfills
        ):
            return False
        self._history_backfills[agent_id] = asyncio.Event()
        return True

    def end_history_backfill(self, agent_id: str) -> None:
        """Release one history-backfill reservation and wake waiting invocations."""
        event = self._history_backfills.pop(agent_id, None)
        if event is not None:
            event.set()

    async def _begin_invocation(self, agent_id: str) -> None:
        self._invocation_waiters[agent_id] = self._invocation_waiters.get(agent_id, 0) + 1
        try:
            while True:
                event = self._history_backfills.get(agent_id) or self._reclaim_holds.get(agent_id)
                if event is None:
                    break
                await event.wait()
        finally:
            waiting = self._invocation_waiters.get(agent_id, 1) - 1
            if waiting > 0:
                self._invocation_waiters[agent_id] = waiting
            else:
                self._invocation_waiters.pop(agent_id, None)
        self._active_invocations[agent_id] = self._active_invocations.get(agent_id, 0) + 1

    def _end_invocation(self, agent_id: str) -> None:
        active = self._active_invocations.get(agent_id, 1) - 1
        if active > 0:
            self._active_invocations[agent_id] = active
        else:
            self._active_invocations.pop(agent_id, None)
            if agent_id in self._reclaim_pending:
                self._ensure_reclaim_task()
            self._schedule_workspace_archive(agent_id)

    def schedule_workspace_archive(self, agent_id: str) -> None:
        """Archive a CubeSandbox workspace in the background, coalescing overlaps.

        Runs after a turn or workspace file mutation, so it never delays the
        reply or upload response. If an archive is already in flight for this
        agent, marks it dirty so one follow-up pass runs after the current pass
        finishes. Backends without ``archive_workspace`` (local, docker,
        filesystem) are skipped silently.
        """
        if self._workspace_archiver(agent_id) is None:
            return
        dirty = getattr(self, "_archive_dirty", None)
        if dirty is None:
            dirty = set()
            self._archive_dirty = dirty
        if agent_id in self._archive_tasks:
            dirty.add(agent_id)
            return

        async def _run() -> None:
            try:
                while True:
                    dirty.discard(agent_id)
                    current = self._workspace_archiver(agent_id)
                    if current is None:
                        return
                    try:
                        await asyncio.to_thread(current)
                    except Exception:  # noqa: BLE001 - never fail a turn over a mirror
                        logger.warning("workspace archive failed for %s", agent_id, exc_info=True)
                        return
                    if agent_id not in dirty:
                        return
            finally:
                self._archive_tasks.pop(agent_id, None)

        self._archive_tasks[agent_id] = asyncio.get_running_loop().create_task(_run())

    def _schedule_workspace_archive(self, agent_id: str) -> None:
        self.schedule_workspace_archive(agent_id)

    def _workspace_archiver(self, agent_id: str) -> Callable[[], int] | None:
        """Return the backend's archive callable, if this agent runs in a sandbox."""
        if self._harness_manager is None:
            return None
        try:
            agent = self._harness_manager.get_agent(agent_id).agent
        except Exception:  # noqa: BLE001 - agent may be reloading or gone
            return None
        backend = getattr(agent, "backend", None)
        if not getattr(backend, "archives_workspace", False):
            default = getattr(backend, "default", None)
            if not getattr(default, "archives_workspace", False):
                return None
            backend = default
        archive = getattr(backend, "archive_workspace", None)
        return archive if callable(archive) else None

    @asynccontextmanager
    async def _track_invocation(self, agent_id: str) -> AsyncIterator[None]:
        await self._begin_invocation(agent_id)
        try:
            yield
        finally:
            self._end_invocation(agent_id)

    def _chat_recovery(
        self, agent_id: str, req: dict[str, Any], state: dict[str, Any]
    ) -> dict[str, Any]:
        """Build harness resume/retry options from the host's private turn state."""
        agent = None
        with suppress(Exception):
            agent = (
                self._harness_manager.get_agent(agent_id).agent if self._harness_manager else None
            )
        protocol = getattr(agent, "protocol", None)
        manual = state.pop("resume_checkpoint", None)
        from ydsz.infra.agents.managed import is_managed_agent  # noqa: PLC0415

        if getattr(protocol, "supports_model_resume", False) is not True or is_managed_agent(
            self.get_row(agent_id)
        ):
            if manual:
                raise ValueError("This agent does not support model recovery")
            return {}
        cfg = self.get_config(agent_id)
        retry = resolve_model_retry(cfg)
        attempts = cfg.get("turn_resume_max_attempts")
        maximum = min(10, max(0, attempts)) if isinstance(attempts, int) else 0
        # The signature is a guard, never a source of authority. Every request
        # is rebuilt with the current user's permissions and resource policies.
        scope = {
            k: req.get(k)
            for k in (
                "agent_id",
                "thread_id",
                "user",
                "allowed_tools",
                "skills",
                "mcp_servers",
                "conversation_mode",
            )
        }
        fingerprint = hashlib.sha256(
            json.dumps(scope, sort_keys=True, default=str).encode()
        ).hexdigest()
        state.update(scope=fingerprint, maximum=maximum)
        state.pop("checkpoint", None)
        if manual and state.pop("resume_scope", None) != fingerprint:
            raise ValueError("Turn resources changed, cannot resume")
        opts = req.get("configurable") or {}
        automatic = opts.get("ydsz_auto_route") is True
        ref = str(req.get("model") or opts.get("model") or "")

        def decide(exc: Exception, checkpoint: dict[str, Any]) -> float | None:
            from langgraph.errors import GraphRecursionError

            if isinstance(exc, GraphRecursionError) or transient_model_failure(exc):
                state["checkpoint"] = checkpoint
            count = int(state.get("count", 0))
            if (
                not transient_model_failure(exc)
                or count >= maximum
                or state.get("sent_partial")
                or state.get("stopped")
            ):
                return None
            state["interruption"] = provider_status(exc) or type(exc).__name__
            delay = min(retry.max_delay, retry.initial_delay * 2**count) * random.uniform(0.8, 1.0)
            return float(max(delay, self._model_health.retry_after(ref) if automatic else 0.0))

        return {"on_model_failure": decide, "resume_checkpoint": manual}

    async def stream(self, agent_id: str, request: dict[str, Any]) -> AsyncIterator[Any]:
        """Stream harness chunks (Langfuse tracing handled inside ydsz-harness)."""
        if self._harness_manager is None:
            raise self._unavailable_error(agent_id)

        thread_id = str(request.get("thread_id") or "")
        async with (
            self._thread_execution_lock(agent_id, thread_id),
            self._track_invocation(agent_id),
        ):
            self._apply_pending_bootstrap_graph_refresh(agent_id)
            request = dict(request)
            recovery = request.pop("_ydsz_turn", None)
            req = self._prepare_stream_request(agent_id, request)
            if recovery is not None:
                recovery["recursion_limit"] = req.get("recursion_limit") or 9999
            await attach_managed_turn(self, agent_id, req)
            from ydsz.infra.agents.teams.file_target import (  # noqa: PLC0415
                bind_turn_file_target,
            )

            with (
                hitl_thread_scope(thread_id_from_request(req)),
                turn_model_scope(self._stream_model_label(agent_id, req, thread_id)),
                bind_turn_file_target(req),
            ):
                options = (
                    self._chat_recovery(agent_id, req, recovery) if recovery is not None else {}
                )
                async for chunk in self._harness_manager.stream(
                    agent_id, cast(Any, req), **options
                ):
                    yield chunk
            self._apply_pending_bootstrap_graph_refresh(agent_id)

    async def call(self, agent_id: str, request: dict[str, Any]) -> dict[str, Any]:
        """Non-streaming harness invocation (one-shot agent call)."""
        if self._harness_manager is None:
            raise self._unavailable_error(agent_id)
        async with self._track_invocation(agent_id):
            self._apply_pending_bootstrap_graph_refresh(agent_id)
            req = self._prepare_stream_request(agent_id, request)
            thread_id = str(req.get("thread_id") or thread_id_from_request(req) or "")
            await attach_managed_turn(self, agent_id, req)
            from ydsz.infra.agents.teams.file_target import (  # noqa: PLC0415
                bind_turn_file_target,
            )

            with (
                hitl_thread_scope(thread_id_from_request(req)),
                turn_model_scope(self._stream_model_label(agent_id, req, thread_id)),
                bind_turn_file_target(req),
            ):
                result = await self._harness_manager.call(agent_id, cast(Any, req))
            self._apply_pending_bootstrap_graph_refresh(agent_id)
        if not isinstance(result, dict):
            return {"result": result}
        return result

    async def resume_hitl(
        self,
        agent_id: str,
        thread_id: str,
        decisions: list[dict[str, Any]],
    ) -> AsyncIterator[Any]:
        """Resume a paused HITL interrupt for *thread_id*."""
        if self._harness_manager is None:
            raise self._unavailable_error(agent_id)
        async with (
            self._thread_execution_lock(agent_id, thread_id),
            self._track_invocation(agent_id),
        ):
            self._apply_pending_bootstrap_graph_refresh(agent_id)
            with (
                hitl_thread_scope(thread_id),
                turn_model_scope(self._stream_model_label(agent_id, {}, thread_id)),
            ):
                async for chunk in self._harness_manager.resume_hitl(
                    agent_id, thread_id, decisions
                ):
                    yield chunk
            self._apply_pending_bootstrap_graph_refresh(agent_id)

    def cancel_stream(self, agent_id: str, thread_id: str) -> None:
        """Signal ydsz-harness to stop the active stream for *(agent_id, thread_id)*."""
        if self._harness_manager is not None:
            self._harness_manager.cancel(agent_id, thread_id)

    def get_thread_model(self, agent_id: str, thread_id: str) -> str | None:
        if self._harness_manager is None:
            return None
        return self._harness_manager.get_thread_model(agent_id, thread_id)

    def set_thread_model(self, agent_id: str, thread_id: str, model: str) -> None:
        if self._harness_manager is not None:
            self._harness_manager.set_thread_model(agent_id, thread_id, model)

    def clear_thread_model(self, agent_id: str, thread_id: str) -> None:
        if self._harness_manager is not None:
            self._harness_manager.clear_thread_model(agent_id, thread_id)

    def _resolve_configured_fallback_model_ref(self) -> str | None:
        """Return the configured fallback without applying runtime health."""
        name, model_id = self._repos.settings_repo.get_active_model()
        if name and model_id:
            ref = f"{name}/{model_id}"
            if self._providers.is_model_ref_usable(ref):
                return ref
        return self._providers.resolve_first_model_ref()

    def _user_is_admin(self, user_id: int) -> bool:
        row = self._repos.user_repo.get(user_id)
        return row is not None and str(getattr(row, "role", "")) == "admin"

    def _assert_model_ref(self, user_id: int, model_ref: str | None) -> None:
        from ydsz.infra.users.groups import RESOURCE_MODEL, GroupAccess  # noqa: PLC0415

        ref = (_canonicalize_model_ref_for_grants(self._repos, model_ref) or "").strip()
        if not ref or ref.lower() == "auto" or "/" not in ref:
            return
        if user_id <= 0:
            raise YdszError(
                ErrorCode.RESOURCE_NOT_ALLOWED,
                "resource is not visible to this user",
            )
        GroupAccess(self._repos).assert_allowed(
            user_id=user_id,
            is_admin=self._user_is_admin(user_id),
            resource_type=RESOURCE_MODEL,
            resource_key=ref,
            is_owner=False,
        )

    def _assert_named_storage_backends(self, user_id: int, backend: Any) -> None:
        from ydsz.infra.backend.resolver import collect_named_storage_backend_refs  # noqa: PLC0415
        from ydsz.infra.users.groups import RESOURCE_STORAGE_BACKEND, GroupAccess  # noqa: PLC0415

        refs = collect_named_storage_backend_refs(backend)
        if not refs:
            return
        access = GroupAccess(self._repos)
        is_admin = self._user_is_admin(user_id)
        for name in refs:
            access.assert_allowed(
                user_id=user_id,
                is_admin=is_admin,
                resource_type=RESOURCE_STORAGE_BACKEND,
                resource_key=str(name),
                is_owner=False,
            )

    def _skill_package_shared_with(self, user_id: int, package: Any) -> bool:
        """Private packages stay with the owner. Groups cannot open them."""
        if self._user_is_admin(user_id):
            return True
        if str(user_id) == str(getattr(package, "created_by", "")):
            return True
        return bool(getattr(package, "shared", False))

    def _skill_package_visible(self, user_id: int, package: Any) -> bool:
        from ydsz.infra.users.groups import RESOURCE_SKILL_PACKAGE, GroupAccess  # noqa: PLC0415

        if not self._skill_package_shared_with(user_id, package):
            return False
        return GroupAccess(self._repos).allows(
            user_id=user_id,
            is_admin=self._user_is_admin(user_id),
            resource_type=RESOURCE_SKILL_PACKAGE,
            resource_key=str(package.id),
            is_owner=str(user_id) == str(package.created_by),
        )

    def _assert_skill_packages_visible(self, user_id: int, package_ids: list[str]) -> None:
        from ydsz.infra.users.groups import RESOURCE_SKILL_PACKAGE, GroupAccess  # noqa: PLC0415

        access = GroupAccess(self._repos)
        is_admin = self._user_is_admin(user_id)
        for package_id in package_ids:
            package = self._repos.skill_package_repo.get(package_id)
            if package is None:
                continue
            if not self._skill_package_shared_with(user_id, package):
                raise YdszError(ErrorCode.SKILL_PACKAGE_NOT_FOUND, "skill package not found")
            access.assert_allowed(
                user_id=user_id,
                is_admin=is_admin,
                resource_type=RESOURCE_SKILL_PACKAGE,
                resource_key=str(package.id),
                is_owner=str(user_id) == str(package.created_by),
            )

    def model_ref_allowed_for_user(self, user_id: int, ref: str) -> bool:
        """Whether *user_id* may use *ref* under the group model-grant layer."""
        from ydsz.infra.users.groups import model_ref_allowed

        if user_id <= 0:
            return False
        canonical = _canonicalize_model_ref_for_grants(self._repos, ref)
        return model_ref_allowed(
            self._repos,
            user_id=user_id,
            is_admin=self._user_is_admin(user_id),
            model_ref=canonical,
        )

    def resolve_fallback_model_ref(self, *, user_id: int | None = None) -> str | None:
        """Return the first healthy model for an automatic route."""

        def _allowed(ref: str) -> bool:
            if user_id is None:
                return True
            return self.model_ref_allowed_for_user(user_id, ref)

        configured = self._resolve_configured_fallback_model_ref()
        if configured and self._model_health.is_routable(configured) and _allowed(configured):
            return configured
        for candidate in self._providers.list_auto_route_candidates(needs_multimodal=False):
            if self._model_health.is_routable(candidate.ref) and _allowed(candidate.ref):
                return candidate.ref
        return None

    def is_auto_route_model_available(self, ref: str) -> bool:
        """Return whether a usable model can start an automatic route now."""
        return self._providers.is_model_ref_usable(ref) and self._model_health.is_routable(ref)

    # ------------------------------------------------------------------
    # Hot-reload — rebuild harness agents after config / provider changes
    # ------------------------------------------------------------------

    async def reload(self, agent_id: str) -> None:
        """Rebuild harness runtime for one agent (e.g. after plugin install)."""
        from ydsz.infra.metrics import METRICS  # noqa: PLC0415

        METRICS.inc("agent_reloads_total")
        await self._reload_agent(agent_id)

    async def reload_all(self) -> None:
        """Rebuild harness runtime for every enabled agent (bounded parallel)."""
        from ydsz.infra.metrics import METRICS  # noqa: PLC0415

        METRICS.inc("agent_reloads_total")
        agent_ids = [
            row.agent_id for row in self._repos.agent_repo.list_all(include_disabled=False)
        ]
        await self._reload_agents(agent_ids)

    def reload_ydsz_harnesss(self) -> None:
        """Rebuild harness agents in place (e.g. after tool-guard rules changed on disk).

        Does not rebuild Ydsz Worker-side agent config from the DB — use :meth:`reload` for that.
        """
        if self._harness_manager is not None:
            self._harness_manager.rebuild_all_agents()

    def _agent_uses_auto_default(self, row: AgentRow) -> bool:
        cfg = self.get_config(row.agent_id)
        return self._providers.resolve_explicit_default_model(row, cfg) is None

    def get_global_memory_defaults(self) -> GlobalMemoryDefaults:
        """Return the process-wide default memory extraction settings."""
        return load_global_memory_defaults(self._repos.settings_repo)

    async def save_global_memory_defaults(
        self,
        defaults: GlobalMemoryDefaults,
    ) -> tuple[GlobalMemoryDefaults, list[str]]:
        """Persist global memory defaults and reload all inheriting enabled agents."""
        before = self.get_global_memory_defaults()
        saved = save_global_memory_defaults(self._repos.settings_repo, defaults)
        affected = await self.on_global_memory_defaults_changed(
            aux_model_changed=before.aux_model != saved.aux_model,
            rules_changed=(
                before.extract_keep_rules != saved.extract_keep_rules
                or before.extract_skip_rules != saved.extract_skip_rules
            ),
        )
        return saved, affected

    async def on_global_memory_defaults_changed(
        self,
        *,
        aux_model_changed: bool,
        rules_changed: bool,
    ) -> list[str]:
        """Return affected enabled agents, refreshing active runtimes when available."""
        if not aux_model_changed and not rules_changed:
            return []
        rows = self._repos.agent_repo.list_all(include_disabled=False)
        impact: list[str] = []
        for row in rows:
            cfg = parse_config_json(row.config_json)
            raw_mem = cfg.get("memory")
            mem = raw_mem if isinstance(raw_mem, dict) else {}
            if mem.get("memory_enabled") is False:
                continue
            inherits_model = aux_model_changed and infer_aux_model_mode(mem) == "inherit"
            inherits_rules = rules_changed and infer_extract_rules_mode(mem) == "inherit"
            if inherits_model or inherits_rules:
                impact.append(row.agent_id)
        if self._harness_manager is not None and impact:
            stopped = {row.agent_id for row in rows if row.last_state == "stopped"}
            await self._reload_agents([aid for aid in impact if aid not in stopped])
        return impact

    def _memory_aux_provider_impact_ids(
        self,
        *,
        provider_name: str,
        rows: list[AgentRow],
    ) -> set[str]:
        """Agents whose effective or live memory aux model references *provider_name*."""
        prefix = f"{provider_name}/"
        global_defaults = self.get_global_memory_defaults()
        impact: set[str] = set()
        memory_enabled_ids: set[str] = set()
        for row in rows:
            cfg = parse_config_json(row.config_json)
            raw_mem = cfg.get("memory")
            mem = raw_mem if isinstance(raw_mem, dict) else {}
            if mem.get("memory_enabled") is False:
                continue
            memory_enabled_ids.add(row.agent_id)
            effective = resolve_effective_memory_defaults(mem, global_defaults)
            if effective.effective_aux_model and effective.effective_aux_model.startswith(prefix):
                impact.add(row.agent_id)
        if self._harness_manager is not None:
            for entry in self._harness_manager.list_agents():
                aid = getattr(entry, "agent_id", None)
                if not isinstance(aid, str) or aid not in memory_enabled_ids:
                    continue
                built_cfg = getattr(entry, "config", None)
                if getattr(built_cfg, "memory_enabled", True) is False:
                    continue
                for field_name in ("memory_aux_light_model", "memory_aux_heavy_model"):
                    ref = getattr(built_cfg, field_name, None)
                    if isinstance(ref, str) and ref.startswith(prefix):
                        impact.add(aid)
        return impact

    def _provider_reload_impact_ids(
        self,
        *,
        provider_name: str | None = None,
        active_model_changed: bool = False,
    ) -> list[str]:
        """Agent IDs that must be rebuilt after a provider / active-model change."""
        rows = self._repos.agent_repo.list_all(include_disabled=False)
        if provider_name is None and not active_model_changed:
            return [row.agent_id for row in rows]

        enabled_ids = {row.agent_id for row in rows}
        impact: set[str] = set()
        include_auto = active_model_changed
        if provider_name and not include_auto:
            active_name, _ = self._repos.settings_repo.get_active_model()
            include_auto = active_name == provider_name

        for row in rows:
            if row.last_state in _AGENT_STATES_NEEDING_MODEL_RELOAD or (
                include_auto and self._agent_uses_auto_default(row)
            ):
                impact.add(row.agent_id)

        if provider_name:
            for ref in self.find_agents_using_provider(provider_name):
                aid = ref.get("agent_id")
                if isinstance(aid, str) and aid in enabled_ids:
                    impact.add(aid)
            impact.update(
                self._memory_aux_provider_impact_ids(
                    provider_name=provider_name,
                    rows=rows,
                )
            )

        return sorted(impact)

    async def _reload_agents(self, agent_ids: list[str]) -> None:
        """Reload agents concurrently with a fixed concurrency cap."""
        if not agent_ids:
            return
        sem = asyncio.Semaphore(_PROVIDER_RELOAD_CONCURRENCY)

        async def _one(agent_id: str) -> None:
            async with sem:
                try:
                    await self._reload_agent(agent_id)
                except Exception:
                    logger.exception("Parallel reload failed for agent %s", agent_id)

        await asyncio.gather(*(_one(agent_id) for agent_id in agent_ids))

    async def on_provider_changed(
        self,
        *,
        provider_name: str | None = None,
        active_model_changed: bool = False,
    ) -> None:
        """Sync harness factory from DB, then reload impacted agents (awaited).

        When *provider_name* or *active_model_changed* is set, only the impact set
        is rebuilt. With neither set (backup restore, OAuth, unknown), all enabled
        agents are rebuilt in parallel.
        """
        if self._harness_manager is None:
            return
        providers = self._providers.build_harness_configs()
        sync_providers_to_harness(
            self._harness_manager,
            providers,
            shared_factory=self._harness_manager.shared_factory,
        )
        if self._harness_manager.shared_factory is None:
            return
        await self._reload_agents(
            self._provider_reload_impact_ids(
                provider_name=provider_name,
                active_model_changed=active_model_changed,
            )
        )

    # ------------------------------------------------------------------
    # Connectors & MCP — OAuth refresh and pre-chat tool loading
    # ------------------------------------------------------------------

    async def reload_connectors(
        self,
        agent_id: str,
        *,
        connector_user_id: int | None = None,
    ) -> None:
        """Refresh connector OAuth tokens and reload harness MCP tool registrations."""
        from ydsz.infra.agents.teams import is_team_agent

        row = self.get_row(agent_id)
        if row is None or is_team_agent(row):
            return
        uid = self._connector_uid_for(row, connector_user_id=connector_user_id)
        if uid is None:
            logger.warning(
                "agent %s: skip connector reload — agent.user_id is NULL and no connector_user_id",
                agent_id,
            )
            return
        self._connector_user_override[agent_id] = uid
        try:
            svc = self._connector_svc
            for inst in self._repos.connector_repo.list_visible(uid):
                if inst.status != "active":
                    continue
                await svc.ensure_fresh_credentials(inst.instance_id, inst.kind)
            await self._reload_agent(agent_id)
        finally:
            self._connector_user_override.pop(agent_id, None)

    async def reload_connectors_for_user(self, user_id: int) -> None:
        self.invalidate_mcp_tool_cache(user_id)
        reloaded: set[str] = set()
        for row in self._repos.agent_repo.list_by_user(user_id, include_disabled=False):
            await self.reload_connectors(row.agent_id, connector_user_id=user_id)
            reloaded.add(row.agent_id)
        # Shared agents (user_id IS NULL) still need this user's connector MCP configs.
        for row in self._repos.agent_repo.list_all(include_disabled=False):
            if row.user_id is not None or row.agent_id in reloaded:
                continue
            await self.reload_connectors(row.agent_id, connector_user_id=user_id)

    def invalidate_mcp_tool_cache(self, user_id: int | None = None) -> None:
        """Drop cached custom MCP tools (one user, or all users when ``user_id`` is None)."""
        if user_id is None:
            self._mcp_tool_cache.clear()
            self._mcp_tool_cache_locks.clear()
            return
        for cache_key in [k for k in self._mcp_tool_cache if k[0] == user_id]:
            del self._mcp_tool_cache[cache_key]
        for lock_key in [k for k in self._mcp_tool_cache_locks if k[0] == user_id]:
            del self._mcp_tool_cache_locks[lock_key]

    def mcp_server_labels_for_user(self, user_id: int) -> dict[str, str]:
        labels: dict[str, str] = {}
        for inst in self._connector_svc.list_instances_for_api(user_id):
            name = str(inst["mcp_server_name"])
            display_name = str(inst.get("display_name") or name)
            labels[name] = display_name.strip() or name
        return labels

    def resolve_tool_display_name_for_chat(
        self,
        *,
        agent_id: str,
        user_id: int | None,
        tool_name: str,
        locale: str,
    ) -> str:
        from ydsz.i18n.domains.tools import resolve_tool_display_name

        uid = user_id
        if uid is None:
            row = self.get_row(agent_id)
            uid = self._connector_uid_for(row) if row is not None else None
        mcp_labels = self.mcp_server_labels_for_user(uid) if uid is not None else {}
        return resolve_tool_display_name(
            tool_name,
            locale,
            mcp_server_labels=mcp_labels,
            plugin_labels=self._plugin_tool_labels.get(agent_id, {}),
        )

    async def _server_lock(self, user_id: int, server_name: str) -> asyncio.Lock:
        key = (user_id, server_name)
        async with self._mcp_tool_cache_guard:
            lock = self._mcp_tool_cache_locks.get(key)
            if lock is None:
                lock = asyncio.Lock()
                self._mcp_tool_cache_locks[key] = lock
            return lock

    async def _get_or_load_mcp_tools(
        self,
        user_id: int,
        server_name: str,
        spec: dict[str, Any],
    ) -> list[Any]:
        """Load custom MCP tools once per user/server/fingerprint; share across agents."""
        from ydsz_harness.mcp import aload_mcp_tools

        from ydsz.infra.connectors.mcp_tool_cache import (
            fingerprint_mcp_spec,
            wrap_tools_for_shared_use,
        )

        fp = fingerprint_mcp_spec(spec)
        cache_key = (user_id, server_name, fp)
        cached = self._mcp_tool_cache.get(cache_key)
        if cached is not None:
            return cached

        async with self._mcp_tool_cache_guard:
            cached = self._mcp_tool_cache.get(cache_key)
            if cached is not None:
                return cached
            load_lock = self._mcp_tool_cache_locks.get((user_id, server_name))
            if load_lock is None:
                load_lock = asyncio.Lock()
                self._mcp_tool_cache_locks[(user_id, server_name)] = load_lock

        async with load_lock:
            cached = self._mcp_tool_cache.get(cache_key)
            if cached is not None:
                return cached
            from ydsz.infra.utils.env_file import (  # noqa: PLC0415
                env_file_path,
                load_env_file,
                overlay_stdio_spec_env,
            )

            global_env = load_env_file(env_file_path(self._paths.root))
            load_spec = overlay_stdio_spec_env(spec, global_env)
            raw = await aload_mcp_tools({server_name: load_spec})
            from ydsz.infra.agents.plugins.plugin_tool_names import (  # noqa: PLC0415
                sanitize_plugin_tool_names,
            )

            sanitize_plugin_tool_names(raw)
            server_lock = await self._server_lock(user_id, server_name)
            wrapped = wrap_tools_for_shared_use(raw, server_lock)
            self._mcp_tool_cache[cache_key] = wrapped
            stale = [
                key
                for key in self._mcp_tool_cache
                if key[0] == user_id and key[1] == server_name and key[2] != fp
            ]
            for key in stale:
                del self._mcp_tool_cache[key]
            logger.info(
                "mcp tool cache store user=%s server=%s fingerprint=%s tools=%d",
                user_id,
                server_name,
                fp,
                len(wrapped),
            )
            return wrapped

    def merge_turn_mcp_servers(
        self,
        user_id: int,
        explicit: list[str] | None,
        *,
        apply_defaults: bool | None = None,
        extra_defaults: list[str] | None = None,
        agent_owner_id: int | None = None,
    ) -> list[str] | None:
        """Resolve turn MCP servers vs default_open plus optional expert defaults."""
        return self._connector_svc.merge_turn_mcp_servers(
            user_id,
            explicit,
            apply_defaults=apply_defaults,
            extra_defaults=extra_defaults,
            agent_owner_id=agent_owner_id,
        )

    def default_mcp_servers(self, agent_id: str) -> list[str]:
        """Composer MCP servers selected on the expert for new sessions."""
        from ydsz.infra.agents.teams import is_team_agent

        row = self._repos.agent_repo.get(agent_id)
        if row is None or is_team_agent(row):
            return []
        return id_list_from_row(row, "mcp_servers")

    def default_knowledge_base_ids(self, agent_id: str) -> list[str]:
        """Composer knowledge bases selected on the expert for new sessions."""
        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            return []
        return id_list_from_row(row, "knowledge_base_ids")

    async def prepare_chat_mcp(
        self,
        agent_id: str,
        names: list[str] | None,
        *,
        connector_user_id: int | None = None,
    ) -> list[str]:
        """Ensure requested MCP servers are configured and tools are loaded before chat.

        Custom MCP tools are loaded on demand and shared via a user-level cache.
        Built-in connectors still use reload_connectors when missing.

        Returns server names that still have no loaded tools after reload/retry.
        """
        if not names:
            return []
        from ydsz.infra.agents.teams import is_team_agent

        if is_team_agent(self.get_row(agent_id)):
            return []
        agent = self.get_agent(agent_id)
        row = self.get_row(agent_id)
        uid = self._connector_uid_for(row, connector_user_id=connector_user_id) if row else None
        if uid is None and connector_user_id is not None:
            uid = connector_user_id

        tool_set: frozenset[str] = getattr(agent, "_mcp_tool_name_set", frozenset())
        missing_tools = [n for n in names if not any(t.startswith(f"{n}_") for t in tool_set)]
        logger.info(
            "prepare_chat_mcp agent=%s connector_user_id=%s requested=%s tool_count=%d missing=%s",
            agent_id,
            connector_user_id,
            names,
            len(tool_set),
            missing_tools,
        )
        if not missing_tools:
            matched = sorted(t for t in tool_set if any(t.startswith(f"{n}_") for n in names))
            logger.info(
                "prepare_chat_mcp agent=%s: MCP already ready, matching_tools=%s",
                agent_id,
                matched,
            )
            return []

        custom_configs: dict[str, Any] = {}
        if uid is not None:
            custom_configs = self._connector_svc.custom_harness_configs(uid)

        custom_missing = [n for n in missing_tools if n in custom_configs]
        builtin_missing = [n for n in missing_tools if n not in custom_configs]

        if custom_missing and uid is not None:
            for name in custom_missing:
                spec = custom_configs[name]
                if not isinstance(spec, dict) or not spec.get("transport"):
                    continue
                try:
                    tools = await self._get_or_load_mcp_tools(uid, name, spec)
                except Exception:
                    logger.exception(
                        "prepare_chat_mcp agent=%s: failed loading custom MCP %s",
                        agent_id,
                        name,
                    )
                    continue
                if tools:
                    try:
                        agent.append_mcp_tools(tools)
                    except Exception:
                        logger.exception(
                            "prepare_chat_mcp agent=%s: append_mcp_tools failed for %s",
                            agent_id,
                            name,
                        )
                        continue
                agent.config.mcp_server_configs[name] = dict(spec)

        gateway_missing: list[str] = []
        if builtin_missing and uid is not None:
            gateway_names = gateway_mcp_server_names(
                connector_repo=self._repos.connector_repo,
                user_id=uid,
            )
            gateway_missing = [n for n in builtin_missing if n in gateway_names]
            builtin_missing = [n for n in builtin_missing if n not in gateway_names]

        if gateway_missing and uid is not None:
            await self._attach_gateway_tools(
                agent,
                agent_id=agent_id,
                user_id=uid,
                server_names=gateway_missing,
            )

        if builtin_missing:
            logger.info(
                "Reloading agent %s MCP tools (builtin_missing=%s)",
                agent_id,
                builtin_missing,
            )
            await self.reload_connectors(agent_id, connector_user_id=connector_user_id)
            agent = self.get_agent(agent_id)
            tool_set = getattr(agent, "_mcp_tool_name_set", frozenset())
            still_builtin = [
                n
                for n in builtin_missing
                if n in agent.config.mcp_server_configs
                and not any(t.startswith(f"{n}_") for t in tool_set)
            ]
            still_builtin.extend(
                n for n in builtin_missing if n not in agent.config.mcp_server_configs
            )
            still_builtin = sorted(set(still_builtin))
            if still_builtin:
                from ydsz_harness.mcp import aload_mcp_tools

                from ydsz.infra.utils.env_file import (
                    env_file_path,
                    load_env_file,
                    overlay_stdio_mcp_configs,
                )

                subset = {
                    n: agent.config.mcp_server_configs[n]
                    for n in still_builtin
                    if isinstance(agent.config.mcp_server_configs.get(n), dict)
                    and agent.config.mcp_server_configs[n].get("transport")
                }
                if subset:
                    logger.info(
                        "prepare_chat_mcp agent=%s: targeted MCP reload for %s",
                        agent_id,
                        sorted(subset),
                    )
                    global_env = load_env_file(env_file_path(self._paths.root))
                    extra = await aload_mcp_tools(overlay_stdio_mcp_configs(subset, global_env))
                    if extra:
                        from ydsz.infra.agents.plugins.plugin_tool_names import (  # noqa: PLC0415
                            sanitize_plugin_tool_names,
                        )

                        sanitize_plugin_tool_names(extra)
                        agent.append_mcp_tools(extra)

            # Full reload drops previously appended custom tools — re-inject from cache.
            if custom_configs and uid is not None:
                agent = self.get_agent(agent_id)
                tool_set = getattr(agent, "_mcp_tool_name_set", frozenset())
                for name in names:
                    if name not in custom_configs:
                        continue
                    if any(t.startswith(f"{name}_") for t in tool_set):
                        continue
                    spec = custom_configs[name]
                    if not isinstance(spec, dict) or not spec.get("transport"):
                        continue
                    try:
                        tools = await self._get_or_load_mcp_tools(uid, name, spec)
                    except Exception:
                        logger.exception(
                            "prepare_chat_mcp agent=%s: re-inject custom MCP %s failed",
                            agent_id,
                            name,
                        )
                        continue
                    if tools:
                        agent.append_mcp_tools(tools)
                        agent.config.mcp_server_configs[name] = dict(spec)
                    tool_set = getattr(agent, "_mcp_tool_name_set", frozenset())

        agent = self.get_agent(agent_id)
        tool_set = getattr(agent, "_mcp_tool_name_set", frozenset())
        still_missing = sorted(n for n in names if not any(t.startswith(f"{n}_") for t in tool_set))
        if still_missing:
            logger.warning(
                "prepare_chat_mcp agent=%s: tools still missing for %s",
                agent_id,
                still_missing,
            )
        return still_missing

    async def _attach_gateway_tools(
        self,
        agent: HarnessAgent,
        *,
        agent_id: str,
        user_id: int,
        server_names: list[str],
    ) -> None:
        """Add gateway connector tools to the running agent without rebuilding it.

        A rebuild would drop the harness instance (and with it the checkpointer
        pool an in-flight turn still writes to) only to run the very same
        in-process injection at the end of ``_post_start_agent``.
        """
        repo = self._repos.connector_repo
        for inst in repo.list_visible(user_id):
            if inst.status != "active" or inst.mcp_server_name not in server_names:
                continue
            try:
                await self._connector_svc.ensure_fresh_credentials(inst.instance_id, inst.kind)
            except Exception:
                logger.exception(
                    "prepare_chat_mcp agent=%s: credential refresh failed for %s",
                    agent_id,
                    inst.mcp_server_name,
                )
        for name in server_names:
            agent.config.mcp_server_configs.setdefault(name, {})
        extra = self._agently_write_interrupts(user_id)
        if extra:
            current = {**(getattr(agent.config, "interrupt_on", None) or {}), **extra}
            store = getattr(self, "_hitl_session_store", None)
            if store is not None:
                current = apply_session_bypass(current, store) or current
            agent.config.interrupt_on = current
        inject_missing_gateway_tools(
            agent,
            svc=self._connector_svc,
            connector_repo=repo,
            user_id=user_id,
            agent_id=agent_id,
            mcp_server_configs=agent.config.mcp_server_configs,
        )

    # ------------------------------------------------------------------
    # Settings persistence — push global policy into harness runtime
    # ------------------------------------------------------------------

    def save_langfuse(
        self,
        *,
        enabled: bool,
        public_key: str,
        host: str,
        secret_key: str | None = None,
    ) -> LangfuseSettings:
        """Persist Langfuse settings and push them into the harness runtime."""
        view = self._langfuse.save(
            enabled=enabled,
            public_key=public_key,
            host=host,
            secret_key=secret_key,
        )
        if enabled and self._cls_observability.load().enabled:
            self._repos.settings_repo.set("observability_cls_enabled", "false")
        self._sync_observability_to_harness()
        return view

    async def save_cls(
        self,
        *,
        enabled: bool,
        region: str = "",
        topic_id: str = "",
        application_id: str = "",
        application_name: str = "ydsz-worker",
        access_type: str = "Langfuse",
        use_internal_endpoint: bool = False,
        endpoint: str | None = None,
        mask_content: bool = False,
        auth_mode: str | None = None,
        api_key: str | None = None,
        secret_id: str | None = None,
        secret_key: str | None = None,
        auto_create_app: bool = False,
        logset_id: str | None = None,
        reuse_existing: bool = True,
    ) -> tuple[ClsObservabilitySettings, ClsAgentApplication | None]:
        """Persist Tencent Cloud CLS observability settings and hot-update the harness runtime.

        Supports both API Key (``auth_mode="api_key"``) and Cloud API keys
        (``auth_mode="aksk"``). When ``enabled=True``, ``auto_create_app=True``, and
        ``topic_id`` is empty under ``aksk`` mode, automatically creates (or reuses) a
        CLS AgentObs application via ``CreateAgentApplication``.
        """
        resolved_topic = topic_id.strip()
        resolved_app_id = application_id.strip()
        resolved_app_name = application_name.strip() or "ydsz-worker"
        resolved_access_type = access_type.strip() or "Langfuse"
        provisioned_app: ClsAgentApplication | None = None
        effective_auth_mode = self._cls_observability.resolve_auth_mode(
            auth_mode=auth_mode,
            api_key=api_key,
            secret_id=secret_id,
            secret_key=secret_key,
        )

        if enabled and auto_create_app and not resolved_topic:
            if effective_auth_mode == "api_key":
                raise YdszError(
                    ErrorCode.SLASH_BAD_ARGS,
                    "auto_create_app requires SecretId/SecretKey (auth_mode='aksk'); "
                    "in API Key mode please provide topic_id directly",
                )
            provisioned_app = await self._cls_observability.create_application(
                region=region,
                application_name=resolved_app_name,
                access_type=resolved_access_type,
                logset_id=logset_id,
                reuse_existing=reuse_existing,
                secret_id=secret_id,
                secret_key=secret_key,
            )
            resolved_topic = provisioned_app.topic_id
            resolved_app_id = provisioned_app.application_id
            resolved_app_name = provisioned_app.application_name
            resolved_access_type = provisioned_app.access_type

        view = self._cls_observability.save(
            enabled=enabled,
            region=region,
            topic_id=resolved_topic,
            application_id=resolved_app_id,
            application_name=resolved_app_name,
            access_type=resolved_access_type,
            use_internal_endpoint=use_internal_endpoint,
            endpoint=endpoint,
            mask_content=mask_content,
            auth_mode=auth_mode,
            api_key=api_key,
            secret_id=secret_id,
            secret_key=secret_key,
        )
        self._sync_observability_to_harness()
        return view, provisioned_app

    async def save_decision(
        self,
        *,
        enabled: bool,
        provider: str,
        endpoint: str,
        model: str,
        skills: bool,
        tools: bool,
        team: bool,
        threshold: float,
        tool_min_count: int,
        api_key: str | None = None,
        services: list[dict[str, object]] | None = None,
    ) -> DecisionSettings:
        """Persist the decision switch and rebuild agents so the middleware mounts or not."""
        view = self._decision.save(
            enabled=enabled,
            provider=provider,
            endpoint=endpoint,
            model=model,
            skills=skills,
            tools=tools,
            team=team,
            threshold=threshold,
            tool_min_count=tool_min_count,
            api_key=api_key,
            services=services,
        )
        await self.reload_all()
        return view

    async def probe_decision(
        self,
        *,
        endpoint: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        provider: str | None = None,
    ) -> dict[str, Any]:
        return await self._decision.probe(
            endpoint=endpoint,
            api_key=api_key,
            model=model,
            provider=provider,
        )

    async def save_media_generation(
        self,
        *,
        enabled: bool,
        providers: list[MediaProviderUpdate],
        default_image_provider: str | None,
        default_video_provider: str | None,
    ) -> MediaGenerationSettings:
        """Persist media settings and rebuild running harness agents."""
        view = self._media_generation.save(
            enabled=enabled,
            providers=providers,
            default_image_provider=default_image_provider,
            default_video_provider=default_video_provider,
        )
        await self.reload_all()
        return view

    def save_security(self, policy: SecurityPolicy | dict[str, Any]) -> SecurityPolicy:
        """Persist security policy and push it into harness agents."""
        resolved = self._security.save(policy)
        if self._harness_manager is not None:
            try:
                self._harness_manager.set_security_policy(self._security.harness_policy())
            except Exception:
                logger.exception("failed to apply security policy to running harness agents")
        return resolved

    # ------------------------------------------------------------------
    # Agent config mutations — persona, skills, config_json patches
    # ------------------------------------------------------------------

    async def apply_persona_mbti(self, agent_id: str, code: str) -> AgentRow:
        """Persist MBTI persona on the agent row and reload harness runtime."""
        norm = code.upper()
        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")

        from ydsz.infra.agents.persona import PersonaLoader  # noqa: PLC0415

        loader = PersonaLoader()
        persona_text = loader.render(
            mbti=norm,
            agent_name=row.name,
            user_display="User",
            custom=None,
        )

        cfg = self.get_config(agent_id)
        cfg["persona"] = norm
        self.persist_harness_config(
            agent_id,
            cfg,
            persona_mbti=norm,
            system_prompt=persona_text,
        )
        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
        self._schedule_reload(agent_id)
        return row

    async def update_config_json(self, agent_id: str, config_json: str) -> AgentRow:
        """Patch ``config_json`` and reload the harness runtime in the background."""
        parsed = self._preserve_internal_layout(
            agent_id, parse_config_json(config_json), pin_workspace_dir=True
        )
        lifted = extract_profile_from_config(parsed)
        self._repos.agent_repo.update_config(
            agent_id,
            config_json=dumps_config(parsed),
            **lifted,
        )
        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
        self._schedule_reload(agent_id)
        return row

    async def persist_skills_disabled(self, agent_id: str, disabled: set[str]) -> None:
        """Persist ``skills_disabled`` and hot-sync the running agent (no rebuild).

        Unlike :meth:`update_config_json`, this does not schedule a harness reload.
        Skill enable/disable and marketplace install only need the filter set updated.
        """
        from ydsz.infra.agents.builtin_skills import store_skills_disabled

        cfg = self.get_config(agent_id)
        store_skills_disabled(cfg, disabled)
        self.persist_harness_config(agent_id, cfg)
        self.sync_skills_disabled(agent_id, skills_disabled_set(cfg))

    async def persist_tools_disabled(self, agent_id: str, disabled: set[str]) -> None:
        """Persist builtin ``tools_disabled`` and hot-sync the effective denylist."""
        from ydsz.infra.agents.settings.tool_catalog import normalize_tools_disabled

        cfg = self.get_config(agent_id)
        cleaned = normalize_tools_disabled(sorted(disabled))
        cfg["tools_disabled"] = cleaned
        self.persist_harness_config(agent_id, cfg)
        self.sync_effective_tools_disabled(agent_id)

    async def persist_plugin_tools_config(
        self,
        agent_id: str,
        plugins: dict[str, Any],
    ) -> None:
        """Persist ``config.plugins`` and hot-sync tool denylist (no harness reload)."""
        cfg = self.get_config(agent_id)
        cfg["plugins"] = plugins
        self.persist_harness_config(agent_id, cfg)
        self.sync_effective_tools_disabled(agent_id)

    def _resolve_skill_package_dirs(self, agent_id: str) -> list[str]:
        """Resolve persisted package ids to existing absolute package skill directories."""
        store = SkillPackageStore(
            repo=self._repos.skill_package_repo,
            root=self._paths.skill_packages_dir,
        )
        row = self._repos.agent_repo.get(agent_id)
        owner_id = row.user_id if row is not None else None
        roots: list[str] = []
        for package_id in skill_package_ids_list(self.get_config(agent_id)):
            package = self._repos.skill_package_repo.get(package_id)
            if package is None:
                continue
            if owner_id is not None and not self._skill_package_visible(owner_id, package):
                continue
            roots.append(str(store.package_skills_dir(package_id).resolve()))
        return roots

    @staticmethod
    def _normalize_skills_dir_config(value: Any) -> list[str]:
        if isinstance(value, str | bytes):
            text = str(value).strip()
            return [text] if text else []
        if isinstance(value, Sequence):
            out: list[str] = []
            for item in value:
                text = str(item).strip()
                if text:
                    out.append(text)
            return out
        return []

    @staticmethod
    def _backend_supports_host_skill_packages(
        spec: Any,
        *,
        workspace_dir: Path | None = None,
    ) -> bool:
        """Local backends that can mount global package host paths via skills_dir.

        POSIX defaults use ``root_dir='/'``. Windows defaults scope the backend to
        the agent workspace (``root_dir='/'`` is unsafe across drives) — both are
        local host backends and may attach absolute ``skills_dir`` package roots.
        """
        if not isinstance(spec, dict):
            return False
        kind = str(spec.get("type") or "").lower()
        if kind not in {"local_shell", "filesystem"}:
            return False
        root_dir = str(spec.get("root_dir") or "").strip()
        if not root_dir:
            return False
        if root_dir == "/":
            return True
        if workspace_dir is None:
            return False
        try:
            return Path(root_dir).resolve() == Path(workspace_dir).resolve()
        except OSError:
            return False

    @staticmethod
    def _backend_blocks_acp_outbound(
        spec: Any,
        *,
        workspace_dir: Path | None = None,
    ) -> bool:
        """True when a scoped directory sandbox is active for this backend.

        Used by the dashboard ACP page (via the mirrored TS helper) to lock
        runner enable/edit while viewing a jailed agent. Host-rooted local
        backends (``/``, ``\\``, or empty) and the agent workspace root are
        not treated as a jail. Non-local backends count as blocked for that
        UI. Inbound ``ydsz-worker acp`` and the per-agent ``acp_runner`` tool toggle
        are unaffected.
        """
        if not isinstance(spec, dict):
            return True
        kind = str(spec.get("type") or "").lower()
        if kind not in {"local_shell", "filesystem"}:
            return True
        root_dir = str(spec.get("root_dir") or "").strip()
        if root_dir in {"", "/", "\\"}:
            return False
        if workspace_dir is not None:
            try:
                if Path(root_dir).resolve() == Path(workspace_dir).resolve():
                    return False
            except OSError:
                pass
        return True

    async def persist_skill_package_ids(self, agent_id: str, package_ids: list[str]) -> None:
        """Persist package ids after validation and hot-sync a running agent.

        Unlike :meth:`update_config_json`, this does not schedule a harness rebuild.
        Mounting packages only needs ``skills_dir`` updated so list/enable keep working.
        """
        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
        normalized_ids = self.validate_skill_package_ids(package_ids)
        if row.user_id is not None:
            self._assert_skill_packages_visible(row.user_id, normalized_ids)
        workspace_dir = self.resolve_workspace_dir(agent_id)
        if normalized_ids and not self._backend_supports_host_skill_packages(
            self._backend_spec_for_row(row),
            workspace_dir=workspace_dir,
        ):
            raise YdszError(
                ErrorCode.SKILL_PACKAGE_BACKEND_UNSUPPORTED,
                "skill packages currently support only local_shell/filesystem backends "
                "with host root '/' or the agent workspace root",
            )
        cfg = self.get_config(agent_id)
        self._repos.agent_repo.update_config(
            agent_id,
            skill_package_ids=dump_id_list(normalized_ids),
            config_json=dumps_config(cfg),
        )
        if getattr(row, "kind", None) == "managed":
            fresh = self._repos.agent_repo.get(agent_id)
            if fresh is not None:
                self._link_managed_skill_packages(fresh)
        self.sync_skill_package_dirs(agent_id)

    def sync_skill_package_dirs(self, agent_id: str) -> None:
        """Hot-update ``skills_dir`` on the running harness agent (no rebuild)."""
        try:
            agent = self.get_agent(agent_id)
        except YdszError:
            return
        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            return
        cfg = self.get_config(agent_id)
        backend = self._backend_spec_for_row(row)
        workspace_dir = self.resolve_workspace_dir(agent_id)
        supports_packages = self._backend_supports_host_skill_packages(
            backend,
            workspace_dir=workspace_dir,
        )
        configured = self._normalize_skills_dir_config(cfg.get("skills"))
        package_dirs = self._resolve_skill_package_dirs(agent_id) if supports_packages else []
        if getattr(row, "kind", None) == "managed":
            from ydsz.infra.agents.managed import managed_skill_dir  # noqa: PLC0415

            runner = cfg.get("managed_runner")
            runner_dir = (
                managed_skill_dir(runner.strip())
                if isinstance(runner, str) and runner.strip()
                else ""
            )
            skill_dirs = [runner_dir, *package_dirs] if runner_dir else list(package_dirs)
        else:
            skill_dirs = configured + package_dirs
        config = getattr(agent, "config", None)
        if config is None:
            config = getattr(agent, "_config", None)
        if config is not None and hasattr(config, "skills_dir"):
            config.skills_dir = skill_dirs or None
        reload = getattr(agent, "reload_subagents", None)
        if callable(reload):
            reload()
        else:
            init_graph = getattr(agent, "_init_graph", None)
            if callable(init_graph):
                init_graph()

    def _link_managed_skill_packages(self, row: AgentRow) -> None:
        """Point the runner's skills directory at the selected packages."""
        cfg = self.get_config(row.agent_id)
        runner = cfg.get("managed_runner")
        if not isinstance(runner, str) or not runner.strip():
            return
        from ydsz.infra.agents.managed import link_managed_skill_packages  # noqa: PLC0415

        link_managed_skill_packages(
            self.resolve_workspace_dir(row.agent_id),
            runner.strip(),
            [Path(item) for item in self._resolve_skill_package_dirs(row.agent_id)],
        )

    def _managed_harness_config(
        self,
        row: AgentRow,
        *,
        cfg: dict[str, Any],
        harness_workspace: Path,
        backend: Any,
    ) -> HarnessAgentConfig:
        """Harness config for an ACP-backed agent.

        Chat, workspace files, skills, and subagents still go through the
        same surfaces as an expert. Bootstrap and the model tool stack stay
        off: the connected runner executes the turn. Memory follows this
        expert's stored config and stays off unless that config enables it.
        """
        from ydsz.infra.agents.managed import (  # noqa: PLC0415
            managed_skill_dir,
            managed_subagent_dir,
        )
        from ydsz.infra.agents.workspace.dir import (  # noqa: PLC0415
            system_files_path_from_config,
        )

        acp_user_id = row.user_id
        if acp_user_id is None:
            acp_user_id = self._connector_user_override.get(row.agent_id)
        runners = self._acp_settings.load_runners(acp_user_id) if acp_user_id is not None else {}
        from ydsz.infra.agents.settings.acp import runtime_acp_config  # noqa: PLC0415
        from ydsz.infra.utils.locale import resolve_user_locale  # noqa: PLC0415

        acp_config = runtime_acp_config(runners)
        runner = cfg.get("managed_runner")
        runner_id = runner.strip() if isinstance(runner, str) else ""
        memory_settings = _memory_extract_settings(
            cfg,
            is_ref_usable=self._providers.is_model_ref_usable,
            reasoning_for_ref=self._providers.get_model_reasoning_capability,
            global_defaults=self.get_global_memory_defaults(),
        )
        if memory_settings.get("memory_enabled") is not True:
            memory_settings = {
                key: False
                for key in (
                    "memory_enabled",
                    "memory_capture_enabled",
                    "memory_recall_inject_enabled",
                    "memory_extract_on_session_end",
                )
                if key in _HARNESS_AGENT_CONFIG_FIELDS
            }
        built = HarnessAgentConfig(
            name=_memory_namespace(row.agent_id),
            workspace_dir=harness_workspace,
            system_files_path=system_files_path_from_config(cfg),
            language=resolve_user_locale(
                user_repo=self._repos.user_repo,
                user_id=row.user_id or 0,
            ),
            backend=backend,
            bootstrap_enabled=False,
            acp_runners=acp_config.runners,
            acp_delegate_enabled=False,
            default_timezone=self._config.default_timezone,
            **memory_settings,
        )
        if runner_id and "managed_runner" in _HARNESS_AGENT_CONFIG_FIELDS:
            built.managed_runner = runner_id
            from ydsz.infra.agents.managed import link_managed_skill_packages  # noqa: PLC0415

            package_dirs = self._resolve_skill_package_dirs(row.agent_id)
            link_managed_skill_packages(
                harness_workspace,
                runner_id,
                [Path(item) for item in package_dirs],
            )
            built.skills_dir = [managed_skill_dir(runner_id), *package_dirs]
            if "subagents_path" in _HARNESS_AGENT_CONFIG_FIELDS:
                built.subagents_path = managed_subagent_dir(runner_id)
        return built

    def validate_skill_package_ids(self, package_ids: list[str]) -> list[str]:
        """Normalize package ids and ensure each package still exists."""
        normalized_ids = skill_package_ids_list({"skill_package_ids": package_ids})
        for package_id in normalized_ids:
            if self._repos.skill_package_repo.get(package_id) is None:
                raise YdszError(
                    ErrorCode.SKILL_PACKAGE_NOT_FOUND,
                    f"skill package {package_id!r} not found",
                )
        return normalized_ids

    def persist_knowledge_base_ids(self, agent_id: str, knowledge_base_ids: list[str]) -> None:
        """Persist composer knowledge-base defaults without reloading harness."""
        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
        normalized = (
            self.validate_knowledge_base_ids(row.user_id, knowledge_base_ids)
            if row.user_id is not None
            else skill_package_ids_list({"skill_package_ids": knowledge_base_ids})
        )
        self._repos.agent_repo.update_config(
            agent_id,
            knowledge_base_ids=dump_id_list(normalized),
        )

    def persist_mcp_servers(self, agent_id: str, mcp_servers: list[str]) -> None:
        """Persist composer connector defaults without reloading harness."""
        from ydsz.infra.agents.teams import is_team_agent

        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            raise YdszError(ErrorCode.AGENT_NOT_FOUND, f"agent {agent_id!r} not found")
        if is_team_agent(row):
            self._repos.agent_repo.update_config(agent_id, mcp_servers=dump_id_list([]))
            return
        normalized = (
            self.validate_mcp_servers(row.user_id, mcp_servers)
            if row.user_id is not None
            else skill_package_ids_list({"skill_package_ids": mcp_servers})
        )
        self._repos.agent_repo.update_config(
            agent_id,
            mcp_servers=dump_id_list(normalized),
        )

    def validate_knowledge_base_ids(self, user_id: int, knowledge_base_ids: list[str]) -> list[str]:
        """Normalize ids and ensure each knowledge base is visible to *user_id*."""
        normalized = skill_package_ids_list({"skill_package_ids": knowledge_base_ids})
        if not normalized:
            return []
        visible = {base.id for base in self._repos.knowledge_repo.list_visible(user_id)}
        unknown = [kb_id for kb_id in normalized if kb_id not in visible]
        if unknown:
            raise YdszError(
                ErrorCode.KNOWLEDGE_NOT_FOUND,
                f"knowledge base(s) not found: {', '.join(unknown)}",
            )
        return normalized

    def validate_mcp_servers(self, user_id: int, mcp_servers: list[str]) -> list[str]:
        """Normalize MCP server names and ensure they are available to *user_id*."""
        normalized = skill_package_ids_list({"skill_package_ids": mcp_servers})
        if not normalized:
            return []
        try:
            return list(self._connector_svc.validate_mcp_servers_for_user(user_id, normalized))
        except ValueError as exc:
            raise YdszError(ErrorCode.CONNECTOR_NOT_BOUND, str(exc)) from exc

    def assert_backend_supports_skill_packages(
        self,
        backend_spec: Any | None,
        *,
        workspace_dir: Path | None = None,
    ) -> None:
        """Raise when *backend_spec* cannot mount host skill-package paths."""
        resolved_workspace = workspace_dir or self._paths.agent_workspace("_probe")
        if backend_spec is None:
            resolved = default_agent_backend_spec(resolved_workspace)
        else:
            resolved = resolve_agent_backend_spec(
                backend_spec,
                repo=self._repos.storage_backend_repo,
            )
        if self._backend_supports_host_skill_packages(
            resolved,
            workspace_dir=resolved_workspace,
        ):
            return
        raise YdszError(
            ErrorCode.SKILL_PACKAGE_BACKEND_UNSUPPORTED,
            "skill packages currently support only local_shell/filesystem backends "
            "with host root '/' or the agent workspace root",
        )

    async def refresh_agents_for_package(self, package_id: str) -> None:
        """Hot-sync running agents that mount a changed package."""
        for row in self._repos.agent_repo.list_all(include_disabled=False):
            if package_id not in skill_package_ids_list(self.get_config(row.agent_id)):
                continue
            self.sync_skill_package_dirs(row.agent_id)

    async def strip_skill_package_id(self, package_id: str) -> None:
        """Remove a deleted package id from every agent and hot-sync running agents."""
        for row in self._repos.agent_repo.list_all():
            cfg = self.get_config(row.agent_id)
            package_ids = skill_package_ids_list(cfg)
            if package_id not in package_ids:
                continue
            remaining = [item for item in package_ids if item != package_id]
            self._repos.agent_repo.update_config(
                row.agent_id,
                skill_package_ids=dump_id_list(remaining),
                config_json=dumps_config(cfg),
            )
            self.sync_skill_package_dirs(row.agent_id)

    def resolve_context_max_tokens(self, agent_id: str, *, fallback: int = 128_000) -> int:
        """Return the configured context cap for *agent_id* (``max_input_length``)."""
        return config_context_max_tokens(self.get_config(agent_id), fallback=fallback)

    async def list_skill_summaries(
        self,
        agent_id: str,
        *,
        locale: Locale | None = None,
    ) -> list[dict[str, Any]]:
        """Installed skills for *agent_id* (harness catalog + package ``kind`` labels).

        Harness lists builtin / workspace / ``skills_dir`` entries (all non-builtin as
        ``kind="workspace"``). Ydsz Worker relabels mounted skill-package slugs to
        ``kind="package"`` unless the agent workspace has its own copy.
        """
        from ydsz.infra.utils.frontmatter import parse_frontmatter

        agent = self.get_agent(agent_id)
        cfg = self.get_config(agent_id)
        workspace_dir = self.resolve_workspace_dir(agent_id)
        repaired = repair_workspace_skill_manifests(workspace_dir)
        if repaired:
            logger.warning(
                "repaired invalid UTF-8 skill manifests for agent %s: %s",
                agent_id,
                ", ".join(repaired),
            )

        try:
            harness_rows = list(await agent.list_skill_summaries())
        except (OSError, PermissionError, UnicodeDecodeError, UnicodeError) as exc:
            logger.warning(
                "harness list_skill_summaries failed for agent %s; using workspace fallback: %s",
                agent_id,
                exc,
            )
            harness_rows = list_workspace_skill_summaries(
                workspace_dir,
                skills_disabled=skills_disabled_set(cfg),
            )
        except ExceptionGroup as exc:
            # Starlette/anyio may wrap a single UnicodeDecodeError in a group.
            if not any(
                isinstance(inner, OSError | PermissionError | UnicodeDecodeError | UnicodeError)
                for inner in exc.exceptions
            ):
                raise
            logger.warning(
                "harness list_skill_summaries failed for agent %s; using workspace fallback: %s",
                agent_id,
                exc,
            )
            harness_rows = list_workspace_skill_summaries(
                workspace_dir,
                skills_disabled=skills_disabled_set(cfg),
            )
        # Surface unrepairable manifests that harness silently skipped.
        present = {
            str(row.get("slug") or "").strip()
            for row in harness_rows
            if str(row.get("slug") or "").strip()
        }
        for row in list_workspace_skill_summaries(
            workspace_dir,
            skills_disabled=skills_disabled_set(cfg),
            include_corrupt=True,
        ):
            if not row.get("corrupt"):
                continue
            slug = str(row.get("slug") or "").strip()
            if not slug or slug in present:
                continue
            harness_rows.append(row)
            logger.warning(
                "agent %s skill %s skipped: %s",
                agent_id,
                slug,
                row.get("error") or "corrupt",
            )
        from ydsz_harness.skills import catalog as harness_skill_catalog  # noqa: PLC0415

        if getattr(harness_skill_catalog, "SKILL_PRESENTATION_METADATA_VERSION", 0) < 1:
            workspace = getattr(agent, "workspace", None)
            aread = getattr(workspace, "aread_text", None)
            if callable(aread):
                for index, row in enumerate(harness_rows):
                    if row.get("label") or row.get("display_name"):
                        continue
                    slug = str(row.get("slug") or "").strip()
                    if not slug:
                        continue
                    root = "_builtin_skills" if row.get("kind") == "builtin" else "skills"
                    manifest = await aread(f"{root}/{slug}/SKILL.md")
                    if manifest is None:
                        continue
                    meta, _body = parse_frontmatter(manifest)
                    harness_rows[index] = apply_skill_presentation(row, meta)
        package_ids = skill_package_ids_list(cfg)
        if not package_ids:
            if locale is not None:
                return [localize_skill_summary(row, locale) for row in harness_rows]
            return harness_rows

        disabled = skills_disabled_set(cfg)
        store = SkillPackageStore(
            repo=self._repos.skill_package_repo,
            root=self._paths.skill_packages_dir,
        )
        package_by_slug: dict[str, dict[str, Any]] = {}
        for package_id in package_ids:
            if self._repos.skill_package_repo.get(package_id) is None:
                continue
            for summary in store.list_skill_summaries(package_id):
                slug = str(summary.get("slug") or "").strip()
                if not slug:
                    continue
                name = str(summary.get("name") or slug)
                package_by_slug[slug] = {
                    **summary,
                    "kind": "package",
                    "package_id": package_id,
                    "enabled": slug not in disabled and name not in disabled,
                }

        merged: dict[str, dict[str, Any]] = {}
        for row in harness_rows:
            slug = str(row.get("slug") or "").strip()
            if slug:
                merged[slug] = dict(row)

        workspace = getattr(agent, "workspace", None)
        for slug, package_row in package_by_slug.items():
            has_workspace = False
            if workspace is not None:
                aread = getattr(workspace, "aread_text", None)
                if callable(aread):
                    manifest = await aread(f"skills/{slug}/SKILL.md")
                    if manifest is not None:
                        meta, _body = parse_frontmatter(manifest)
                        has_workspace = not bool(meta.get("removed"))
            if has_workspace:
                if slug in merged:
                    merged[slug]["kind"] = "workspace"
                continue
            merged[slug] = package_row

        kind_order = {"builtin": 0, "package": 1, "workspace": 2}
        rows = sorted(
            merged.values(),
            key=lambda row: (
                kind_order.get(str(row.get("kind")), 99),
                str(row.get("slug", "")),
            ),
        )
        if locale is not None:
            return [localize_skill_summary(row, locale) for row in rows]
        return rows

    async def list_subagent_summaries(self, agent_id: str) -> list[dict[str, Any]]:
        """Installed subagents for *agent_id* (delegates to ydsz-harness catalog)."""
        agent = self.get_agent(agent_id)
        rows = [dict(row) for row in await agent.list_subagent_summaries()]
        await _fill_missing_subagent_colors(agent, rows)
        return rows

    def sync_skills_disabled(self, agent_id: str, disabled: set[str]) -> None:
        """Push ``skills_disabled`` to the running harness agent (hot update)."""
        self.get_agent(agent_id).set_skills_disabled(disabled)

    def sync_tools_disabled(self, agent_id: str, disabled: set[str]) -> None:
        """Push ``tools_disabled`` to the running harness agent (hot update).

        No-op when the agent is not loaded — persisted config still applies on
        the next start via ``_build_harness_config``.
        """
        try:
            agent = self.get_agent(agent_id)
        except YdszError:
            return
        setter = getattr(agent, "set_tools_disabled", None)
        if callable(setter):
            setter(disabled)

    def strip_team_host_runtime_tools(self, agent_id: str) -> None:
        """Drop leftover MCP / connector tools on a running team host."""
        from ydsz.infra.agents.teams import is_team_agent

        if not is_team_agent(self.get_row(agent_id)):
            return
        try:
            agent = self.get_agent(agent_id)
        except YdszError:
            return
        configs = getattr(agent.config, "mcp_server_configs", None)
        mcp_tools = getattr(agent, "_mcp_tools", None)
        if configs:
            agent.config.mcp_server_configs = {}
        if mcp_tools:
            replace = getattr(agent, "replace_mcp_tools", None)
            if callable(replace):
                replace([])
        self.sync_effective_tools_disabled(agent_id)

    def sync_effective_tools_disabled(self, agent_id: str) -> None:
        """Hot-sync builtin + plugin denylist derived from current agent config."""
        from ydsz_harness.plugins import PluginRegistry

        from ydsz.infra.agents.settings.tool_catalog import effective_tools_disabled
        from ydsz.infra.agents.teams import host_tools_disabled, is_team_agent

        cfg = self.get_config(agent_id)
        global_plugins = (
            self._plugin_manager.global_enabled_map() if self._plugin_manager is not None else {}
        )
        registered = [(reg.plugin_id, reg.name) for reg in PluginRegistry().all_tools()]
        disabled = effective_tools_disabled(
            cfg,
            registered_plugin_tools=registered,
            global_plugins=global_plugins,
        )
        if is_team_agent(self.get_row(agent_id)):
            disabled = set(host_tools_disabled(disabled))
        self.sync_tools_disabled(agent_id, disabled)

    # ------------------------------------------------------------------
    # Internal — validation
    # ------------------------------------------------------------------

    def _assert_agent_name_available(
        self,
        user_id: int | None,
        name: str,
        *,
        exclude_agent_id: str | None = None,
    ) -> None:
        if user_id is None:
            return
        for row in self._repos.agent_repo.list_by_user(user_id):
            if row.name == name and row.agent_id != exclude_agent_id:
                raise YdszError(
                    ErrorCode.AGENT_NAME_TAKEN,
                    f"agent name {name!r} already in use",
                )

    # ------------------------------------------------------------------
    # Internal — agent startup & workspace seeding
    # ------------------------------------------------------------------

    async def _complete_create_bootstrap(self, row: AgentRow) -> None:
        """Start harness runtime after create (expert files are already seeded on disk)."""
        try:
            fresh = self._repos.agent_repo.get(row.agent_id)
            if fresh is None:
                return
            agent = await self._start_agent(fresh, init_workspace=True)
            if agent is not None and fresh.template_name:
                reload = getattr(agent, "reload_subagents", None)
                if callable(reload):
                    await asyncio.to_thread(reload)
        except Exception:
            logger.exception("Deferred bootstrap failed for agent %s", row.agent_id)

    async def _start_agent(
        self, row: AgentRow, *, init_workspace: bool = True
    ) -> HarnessAgent | None:
        assert self._harness_manager is not None, "_start_agent called before boot()"
        if self._harness_manager.shared_factory is None:
            self._repos.agent_repo.set_state(row.agent_id, "failed", error=NO_MODELS_CONFIGURED)
            return None
        async with self._lifecycle_lock_for(row.agent_id):
            from ydsz.infra.metrics import METRICS  # noqa: PLC0415

            existing = self._ydsz_harness_or_none(row.agent_id)
            if existing is not None:
                # Idempotent: a concurrent reload/boot may have already registered.
                METRICS.inc("agent_boots_total")
                self._repos.agent_repo.set_state(row.agent_id, "running", error=None)
                logger.info(
                    "Agent %s (%s) already in harness registry — skip create",
                    row.agent_id,
                    row.name,
                )
                return existing
            self._bootstrap_known.pop(row.agent_id, None)
            try:
                from ydsz.infra.agents.teams import is_team_agent  # noqa: PLC0415

                cfg, metadata, tags, user_display = self._agent_runtime_bundle(row)
                # Team hosts already have AGENTS/SOUL/MEMORY from seed_team_template.
                # Never let harness copy builtin skills just to strip them later.
                seed_workspace = (
                    init_workspace
                    and not is_team_agent(row)
                    and getattr(row, "kind", None) != "managed"
                )
                entry = await self._harness_manager.acreate_agent(
                    cfg,
                    agent_id=row.agent_id,
                    metadata=metadata,
                    tags=tags,
                    init_workspace=seed_workspace,
                )
                await self._post_start_agent(row, entry.agent, cfg, user_display=user_display)
                METRICS.inc("agent_boots_total")
                self._repos.agent_repo.set_state(row.agent_id, "running", error=None)
                logger.info("Agent %s (%s) started", row.agent_id, row.name)
                return entry.agent
            except Exception as exc:
                recovered = self._ydsz_harness_or_none(row.agent_id)
                if recovered is not None and self._is_already_registered_error(exc):
                    self._repos.agent_repo.set_state(row.agent_id, "running", error=None)
                    logger.warning(
                        "Agent %s create raced with another loader; using existing registry entry",
                        row.agent_id,
                    )
                    return recovered
                from ydsz.infra.metrics import METRICS  # noqa: PLC0415

                METRICS.inc("agent_boot_errors_total")
                logger.exception("Failed to start agent %s", row.agent_id)
                self._repos.agent_repo.set_state(
                    row.agent_id,
                    "failed",
                    error=format_agent_start_error(exc),
                )
                return None

    async def _post_start_agent(
        self,
        row: AgentRow,
        agent: HarnessAgent,
        cfg: HarnessAgentConfig,
        *,
        user_display: str = "User",
    ) -> None:
        from ydsz.infra.agents.teams import is_team_agent  # noqa: PLC0415

        team_host = is_team_agent(row)
        uid = self._connector_uid_for(row)
        if uid is not None and not team_host:
            inject_missing_gateway_tools(
                agent,
                svc=self._connector_svc,
                connector_repo=self._repos.connector_repo,
                user_id=uid,
                agent_id=row.agent_id,
                mcp_server_configs=cfg.mcp_server_configs,
            )
        if not team_host:
            _sanitize_bound_mcp_tools(agent)
        if team_host:
            self.strip_team_host_runtime_tools(row.agent_id)
        tool_set: frozenset[str] = getattr(agent, "_mcp_tool_name_set", frozenset())
        logger.info(
            "Agent %s started with mcp_servers=%s mcp_tool_count=%d tools_sample=%s",
            row.agent_id,
            sorted(agent.config.mcp_server_configs.keys()),
            len(tool_set),
            sorted(tool_set)[:8],
        )
        if not team_host and getattr(row, "kind", None) != "managed":
            ws = agent.workspace
            try:
                from ydsz.infra.agents.builtin_skills import (  # noqa: PLC0415
                    sync_ydsz_builtin_skills,
                )

                synced_skills = await sync_ydsz_builtin_skills(ws)
                logger.info(
                    "Agent %s: synced Ydsz Worker built-in skills=%s",
                    row.agent_id,
                    synced_skills,
                )
            except Exception:
                logger.warning(
                    "Agent %s: failed to sync Ydsz Worker built-in skills",
                    row.agent_id,
                    exc_info=True,
                )
            if self._plugin_manager is not None:
                agent_plugins = self.get_config(row.agent_id).get("plugins")
                await asyncio.to_thread(
                    self._plugin_manager.sync_skills_to_workspace,
                    ws,
                    agent_plugins=agent_plugins,
                )

        # Patch config when bootstrap finishes, but defer graph recompile until
        # the in-flight turn has fully drained (sync _init_graph mid-stream segfaults).
        if not team_host and not agent.is_bootstrapped():
            agent_id = row.agent_id

            def _on_bootstrap_complete() -> None:
                self._bootstrap_known[agent_id] = True
                self._mark_bootstrap_graph_refresh_pending(agent_id, agent)

            agent.on_bootstrap_complete = _on_bootstrap_complete

    def _mark_bootstrap_graph_refresh_pending(self, agent_id: str, agent: HarnessAgent) -> None:
        """Record DB-backed config updates; graph rebuild runs on the next turn."""
        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            return
        agent._config.system_prompt = row.system_prompt
        if agent._config.memory == ():
            agent._config.memory = None
        self._bootstrap_graph_refresh_pending.add(agent_id)
        logger.info(
            "Bootstrap complete for agent %s — graph refresh deferred to next turn",
            agent_id,
        )

    def _apply_pending_bootstrap_graph_refresh(self, agent_id: str) -> None:
        """Recompile harness graph after bootstrap once no stream is in progress."""
        if agent_id not in self._bootstrap_graph_refresh_pending:
            return
        if self._harness_manager is None:
            return
        try:
            entry = self._harness_manager.get_agent(agent_id)
        except KeyError:
            return
        self._bootstrap_graph_refresh_pending.discard(agent_id)
        try:
            entry.agent._init_graph()
            logger.info("Bootstrap graph refresh applied for agent %s", agent_id)
        except Exception:
            logger.exception("Bootstrap graph refresh failed for agent %s", agent_id)
            self._bootstrap_graph_refresh_pending.add(agent_id)

    def _agent_config_dict(self, row: AgentRow) -> dict[str, Any]:
        cfg = parse_config_json(row.config_json)
        return overlay_skill_package_ids(cfg, row)

    def _backend_spec_for_row(
        self,
        row: AgentRow,
        *,
        cfg: dict[str, Any] | None = None,
        workspace_dir: Path | None = None,
    ) -> Any:
        if cfg is None:
            cfg = self._agent_config_dict(row)
        backend_spec = cfg.get("backend")
        if workspace_dir is None:
            workspace_dir = self.resolve_workspace_dir(row.agent_id)
        if backend_spec is None:
            return default_agent_backend_spec(workspace_dir)
        resolved = resolve_agent_backend_spec(
            backend_spec,
            repo=self._repos.storage_backend_repo,
        )
        # Windows: the dashboard defaults local backends to root_dir "/", which
        # resolves to a drive other than the workspace and breaks path checks.
        neutralized = windows_neutralize_host_root(resolved, workspace_dir=workspace_dir)
        return omit_docker_volumes(neutralized)

    def resolved_backend_spec(self, agent_id: str) -> Any:
        """Backend spec for *agent_id* with Ydsz Worker docker/sandbox enrichments applied."""
        row = self._repos.agent_repo.get(agent_id)
        if row is None:
            return None
        spec = self._prepare_docker_backend(self._backend_spec_for_row(row), row)
        return self._prepare_e2b_compat_backend(self._prepare_cube_backend(spec, row), row)

    def _owner_username(self, row: AgentRow) -> str | None:
        if row.user_id is None:
            return None
        owner = self._repos.user_repo.get(row.user_id)
        if owner is None:
            return None
        return owner.username or None

    @staticmethod
    def _spec_is_opensandbox(spec: Any) -> bool:
        return isinstance(spec, dict) and str(spec.get("type") or "").lower() == "opensandbox"

    def _prepare_docker_backend(self, backend: Any, row: AgentRow) -> Any:
        """Inject Ydsz Worker docker defaults (prefix / agent_id / username) without overwrite."""
        if not isinstance(backend, dict) or backend.get("type") != "docker":
            return backend
        from ydsz.infra.utils.env_file import env_file_path  # noqa: PLC0415

        enriched = enrich_docker_backend_spec(
            backend,
            agent_id=row.agent_id,
            username=self._owner_username(row),
        )
        return inject_docker_global_environment(enriched, env_file_path(self._paths.root))

    @staticmethod
    def _spec_is_cubesandbox(spec: Any) -> bool:
        return spec == "cubesandbox" or (
            isinstance(spec, dict) and spec.get("type") == "cubesandbox"
        )

    @staticmethod
    def _spec_is_e2b_compat(spec: Any) -> bool:
        if spec == "e2b_compat":
            return True
        if not isinstance(spec, dict):
            return False
        if str(spec.get("type") or "").lower() == "e2b_compat":
            return True
        if spec.get("type") == "composite":
            routes = spec.get("routes")
            children = routes.values() if isinstance(routes, dict) else ()
            return any(
                AgentManager._spec_is_e2b_compat(child)
                for child in (spec.get("default"), *children)
            )
        return False

    def _prepare_e2b_compat_backend(self, backend: Any, row: AgentRow) -> Any:
        """Strip untrusted connection fields and bind persistent e2b_compat ownership."""
        if isinstance(backend, dict) and backend.get("type") == "composite":
            return {
                **backend,
                "default": self._prepare_e2b_compat_backend(backend.get("default"), row),
                "routes": {
                    prefix: self._prepare_e2b_compat_backend(route, row)
                    for prefix, route in (backend.get("routes") or {}).items()
                },
            }
        if not self._spec_is_e2b_compat(backend):
            return backend
        spec = backend if isinstance(backend, dict) else {"type": "e2b_compat"}
        allowed = {
            "template",
            "timeout",
            "command_timeout",
            "workspace_dir",
            "auto_pause",
            "ydsz_backend",
        }
        lifecycle = e2b_compat_spec_lifecycle(spec)
        prepared: dict[str, Any] = {
            "type": "e2b_compat",
            "lifecycle": lifecycle,
            **{key: value for key, value in spec.items() if key in allowed},
        }
        if lifecycle != "persistent":
            return prepared
        if row.user_id is None:
            raise ValueError("Persistent e2b_compat sandbox requires an agent with an owner")
        prepared.update(
            {
                "ydsz_scope": e2b_compat_spec_scope(spec),
                "ydsz_user": str(row.user_id),
                "ydsz_agent": row.agent_id,
            }
        )
        return prepared

    @classmethod
    def _agent_persistent_e2b_compat_spec(cls, backend: Any) -> dict[str, Any] | None:
        """Find an agent-owned persistent e2b_compat sandbox, including inside composite."""
        if not isinstance(backend, dict):
            return None
        if (
            str(backend.get("type") or "").lower() == "e2b_compat"
            and e2b_compat_spec_lifecycle(backend) == "persistent"
            and e2b_compat_spec_scope(backend) == "agent"
        ):
            return backend
        if backend.get("type") == "composite":
            routes = backend.get("routes")
            children = routes.values() if isinstance(routes, dict) else ()
            for spec in (backend.get("default"), *children):
                found = cls._agent_persistent_e2b_compat_spec(spec)
                if found is not None:
                    return found
        return None

    def _prepare_cube_backend(self, backend: Any, row: AgentRow) -> Any:
        """Bind CubeSandbox ownership to the persisted agent and trusted host settings."""
        if isinstance(backend, dict) and backend.get("type") == "composite":
            return {
                **backend,
                "default": self._prepare_cube_backend(backend.get("default"), row),
                "routes": {
                    prefix: self._prepare_cube_backend(route, row)
                    for prefix, route in (backend.get("routes") or {}).items()
                },
            }
        if not self._spec_is_cubesandbox(backend):
            return backend
        if row.user_id is None:
            raise ValueError("CubeSandbox requires an agent with an owner")
        spec = backend if isinstance(backend, dict) else {}
        allowed = {"template", "timeout", "command_timeout"}
        scope = cube_spec_scope(spec)
        prepared = {
            "type": "cubesandbox",
            **{key: value for key, value in spec.items() if key in allowed},
            "ydsz_scope": scope,
            "ydsz_user": str(row.user_id),
            "ydsz_agent": row.agent_id,
        }
        prepared.update(self._cube_workspace_backup())
        return prepared

    @staticmethod
    def _cube_workspace_backup() -> dict[str, Any]:
        """Host-level object-storage mirror for CubeSandbox workspaces.

        Read from the environment rather than agent config: an agent must not be
        able to point its own workspace backup at an arbitrary bucket. Absent
        config means no mirror, and a sandbox that is rebuilt starts empty.
        """
        raw = os.environ.get("YDSZ_CUBE_WORKSPACE_BACKUP", "").strip()
        if not raw:
            return {}
        try:
            spec = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("YDSZ_CUBE_WORKSPACE_BACKUP must be a JSON backend spec") from exc
        if not isinstance(spec, dict) or "type" not in spec:
            raise ValueError("YDSZ_CUBE_WORKSPACE_BACKUP must be a JSON object with a 'type' key")
        options: dict[str, Any] = {"workspace_backup": spec}
        path = os.environ.get("YDSZ_CUBE_WORKSPACE_BACKUP_PATH", "").strip()
        if path:
            options["workspace_backup_path"] = path
        prefix = os.environ.get("YDSZ_CUBE_WORKSPACE_BACKUP_PREFIX", "").strip()
        if prefix:
            options["workspace_backup_prefix"] = prefix
        return options

    @classmethod
    def _agent_cube_spec(cls, backend: Any) -> dict[str, Any] | None:
        """Find an agent-owned sandbox, including inside a composite backend."""
        if backend == "cubesandbox":
            return {"type": "cubesandbox"}
        if not isinstance(backend, dict):
            return None
        if backend.get("type") == "cubesandbox" and cube_spec_scope(backend) == "agent":
            return backend
        if backend.get("type") == "composite":
            routes = backend.get("routes")
            children = routes.values() if isinstance(routes, dict) else ()
            for spec in (backend.get("default"), *children):
                cube = cls._agent_cube_spec(spec)
                if cube is not None:
                    return cube
        return None

    def _backend_workspace_for_row(
        self,
        row: AgentRow,
        *,
        cfg: dict[str, Any] | None = None,
        workspace_dir: Path | None = None,
        allow_ephemeral_remote: bool = False,
    ) -> Any:
        """Resolve :class:`BackendWorkspace` for *row* without a running harness agent."""
        from ydsz_harness.backends.workspace import BackendWorkspace  # noqa: PLC0415

        from ydsz.infra.agents.workspace.dir import system_files_path_from_config  # noqa: PLC0415
        from ydsz.infra.backend.opensandbox_deps import ensure_opensandbox_deps  # noqa: PLC0415
        from ydsz.infra.backend.resolve_backend import resolve_octop_backend  # noqa: PLC0415

        if cfg is None:
            cfg = self._agent_config_dict(row)
        if workspace_dir is None:
            workspace_dir = self.resolve_workspace_dir(row.agent_id)
        raw_backend = self._prepare_docker_backend(
            self._backend_spec_for_row(row, cfg=cfg, workspace_dir=workspace_dir),
            row,
        )
        backend = self._prepare_e2b_compat_backend(
            self._prepare_cube_backend(raw_backend, row), row
        )
        if spec_has_ephemeral_sandbox(backend) and not allow_ephemeral_remote:
            # Stopped-agent / seed fallback: do not create a throwaway remote sandbox.
            backend = {
                "type": "filesystem",
                "root_dir": str(workspace_dir),
                "virtual_mode": True,
            }
        elif self._spec_is_opensandbox(backend):
            ensure_opensandbox_deps(allow_install=True)
        from ydsz.infra.backend.compat import adapt_backend_protocol  # noqa: PLC0415

        return BackendWorkspace(
            adapt_backend_protocol(resolve_octop_backend(backend, workspace_dir=workspace_dir)),
            workspace_dir,
            system_files_path=system_files_path_from_config(cfg),
        )

    async def _seed_expert_template(self, row: AgentRow, template_name: str) -> None:
        """Copy bundled expert files into the agent workspace before harness start."""
        if self._expert_catalog is None:
            logger.warning(
                "Agent %s: template_name=%r set but no expert_catalog configured; skipping",
                row.agent_id,
                template_name,
            )
            return

        expert = self._expert_catalog.get(template_name)
        if expert is None:
            logger.warning(
                "Agent %s: expert %r not found in catalog; skipping template copy",
                row.agent_id,
                template_name,
            )
            return

        from ydsz.infra.agents.experts.catalog import (  # noqa: PLC0415
            MANIFEST_FILENAME,
            seed_expert_directory,
        )

        expert_dir = self._expert_catalog.expert_dir(template_name)
        if not expert.files and not (expert_dir / MANIFEST_FILENAME).is_file():
            return

        if self._spec_is_opensandbox(self._backend_spec_for_row(row)):
            if self._harness_manager is None:
                logger.info(
                    "Agent %s: skip expert template seed until runtime (ephemeral OpenSandbox)",
                    row.agent_id,
                )
                return
            try:
                workspace = self._harness_manager.get_agent(row.agent_id).agent.workspace
            except KeyError:
                logger.info(
                    "Agent %s: skip expert template seed until runtime (ephemeral OpenSandbox)",
                    row.agent_id,
                )
                return
        else:
            workspace = self._backend_workspace_for_row(row)
        try:
            count = await seed_expert_directory(
                expert_dir=expert_dir,
                workspace=workspace,
                seed_paths=expert.files,
            )
        except Exception as exc:
            logger.warning(
                "Agent %s: expert template %r seed failed: %s",
                row.agent_id,
                template_name,
                exc,
            )
            return
        logger.info(
            "Agent %s: seeded expert template %r (%d files)",
            row.agent_id,
            template_name,
            count,
        )

    # ------------------------------------------------------------------
    # Internal — background reload worker
    # ------------------------------------------------------------------

    async def _reload_agent(self, agent_id: str) -> None:
        assert self._harness_manager is not None
        async with self._lifecycle_lock_for(agent_id):
            self._bootstrap_graph_refresh_pending.discard(agent_id)
            row = self._repos.agent_repo.get(agent_id)
            if not row or not row.enabled or row.last_state == "stopped":
                await asyncio.to_thread(self._quiesce_ydsz_memory, agent_id)
                await self._harness_manager.aremove_agent(agent_id)
                return
            if self._harness_manager.shared_factory is None:
                return
            try:
                cfg, metadata, tags, user_display = self._agent_runtime_bundle(row)
                entry = await self._harness_manager.arebuild_agent(
                    agent_id,
                    cfg,
                    metadata=metadata,
                    tags=tags,
                )
                await self._post_start_agent(row, entry.agent, cfg, user_display=user_display)
                self._repos.agent_repo.set_state(agent_id, "running", error=None)
            except Exception as exc:
                recovered = self._ydsz_harness_or_none(agent_id)
                if recovered is not None and self._is_already_registered_error(exc):
                    self._repos.agent_repo.set_state(agent_id, "running", error=None)
                    logger.warning(
                        "Agent %s reload raced; keeping existing registry entry",
                        agent_id,
                    )
                    return
                logger.exception("Background reload failed for agent %s", agent_id)
                self._repos.agent_repo.set_state(
                    agent_id,
                    "failed",
                    error=format_agent_start_error(exc),
                )

    def _schedule_reload(self, agent_id: str) -> None:
        """Queue a background harness reload; coalesces rapid successive updates."""
        self._reload_dirty.add(agent_id)
        if self._reload_worker_running.get(agent_id):
            return
        self._reload_worker_running[agent_id] = True
        asyncio.create_task(self._reload_worker(agent_id), name=f"reload-agent-{agent_id}")

    async def _reload_worker(self, agent_id: str) -> None:
        try:
            while agent_id in self._reload_dirty:
                self._reload_dirty.discard(agent_id)
                try:
                    await self._reload_agent(agent_id)
                except Exception:
                    logger.exception("Background reload failed for agent %s", agent_id)
                if agent_id not in self._reload_dirty:
                    break
        finally:
            self._reload_worker_running[agent_id] = False
            if agent_id in self._reload_dirty:
                self._schedule_reload(agent_id)

    # ------------------------------------------------------------------
    # Internal — harness config assembly & stream request prep
    # ------------------------------------------------------------------

    def _agent_runtime_bundle(
        self, row: AgentRow
    ) -> tuple[HarnessAgentConfig, dict[str, Any], list[str], str]:
        from ydsz.infra.utils.browser_media import (  # noqa: PLC0415
            agent_outbound_screenshots_dir,
            configure_browser_profiles_dir,
            configure_browser_screenshots_dir,
            ydsz_browser_profiles_dir,
        )

        configure_browser_screenshots_dir(
            agent_outbound_screenshots_dir(self.resolve_workspace_dir(row.agent_id)),
        )
        # Shared across agents — not under a single agent workspace.
        configure_browser_profiles_dir(ydsz_browser_profiles_dir(self._paths))
        user_display = "User"
        if row.user_id is not None:
            owner = self._repos.user_repo.get(row.user_id)
            if owner is not None:
                user_display = owner.display_name or owner.username or user_display
        cfg = self._build_harness_config(row)
        metadata: dict[str, Any] = {
            "user_id": row.user_id,
            "description": row.description,
            "display_name": row.name,
            "icon": row.icon,
            "template_name": row.template_name,
        }
        self._apply_peer_profile_metadata(metadata, row.agent_id, row.description)
        tags: list[str] = []
        if getattr(row, "kind", None) == "team":
            tags.append("team")
        if row.template_name:
            tags.append(row.template_name)
        return cfg, metadata, tags, user_display

    def _refresh_peer_entry(self, entry: AgentEntry) -> None:
        """Re-read description / guidance cards into a running registry entry."""
        row = self._repos.agent_repo.get(entry.agent_id)
        row_desc = row.description if row is not None else None
        if row is not None and str(row.name or "").strip():
            entry.metadata["display_name"] = row.name
        self._apply_peer_profile_metadata(entry.metadata, entry.agent_id, row_desc)

    def _apply_peer_profile_metadata(
        self,
        metadata: dict[str, Any],
        agent_id: str,
        row_description: str | None,
    ) -> None:
        extra = self._peer_manifest_metadata(agent_id, row_description)
        if row_description and str(row_description).strip():
            metadata["description"] = row_description
        elif extra.get("description"):
            metadata["description"] = extra["description"]
        if "quick_prompts" not in extra:
            return
        prompts = extra["quick_prompts"]
        if isinstance(prompts, list) and prompts:
            metadata["quick_prompts"] = prompts
        else:
            metadata.pop("quick_prompts", None)

    def _peer_manifest_metadata(
        self,
        agent_id: str,
        row_description: str | None,
    ) -> dict[str, Any]:
        """Guidance cards (and fallback description) from workspace ``manifest.json``."""
        extra: dict[str, Any] = {}
        try:
            host = self.resolve_workspace_dir(agent_id, persist_if_missing=False)
        except Exception:
            return extra
        for rel in (Path(".ydsz") / "manifest.json", Path("manifest.json")):
            path = host / rel
            if not path.is_file():
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError, TypeError, ValueError):
                break
            if not isinstance(data, dict):
                break
            prompts = data.get("quick_prompts")
            extra["quick_prompts"] = prompts if isinstance(prompts, list) else []
            if not (row_description or "").strip():
                desc = data.get("description")
                if isinstance(desc, str | dict) and desc:
                    extra["description"] = desc
            break
        return extra

    def _connector_uid_for(
        self,
        row: AgentRow,
        *,
        connector_user_id: int | None = None,
    ) -> int | None:
        override = self._connector_user_override.get(row.agent_id)
        if override is not None:
            return override
        if connector_user_id is not None:
            return connector_user_id
        return row.user_id

    def _prepare_stream_request(self, agent_id: str, request: dict[str, Any]) -> dict[str, Any]:
        from ydsz_harness.plugins import collect_plugin_tool_configs  # noqa: PLC0415

        req = dict(request)
        if req.get("agent_id") is None:
            req["agent_id"] = agent_id
        agent_cfg = self.get_config(agent_id)
        plugins_cfg = agent_cfg.get("plugins")
        tool_configs = collect_plugin_tool_configs(
            plugins_cfg if isinstance(plugins_cfg, dict) else None
        )
        if tool_configs:
            configurable = dict(req.get("configurable") or {})
            configurable["plugin_tool_configs"] = tool_configs
            req["configurable"] = configurable
        return apply_agent_runtime_to_stream_request(req, agent_cfg)

    def _stream_model_label(self, agent_id: str, request: dict[str, Any], thread_id: str) -> str:
        raw = request.get("model")
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
        cfg = request.get("configurable")
        if isinstance(cfg, dict):
            nested = cfg.get("model")
            if isinstance(nested, str) and nested.strip():
                return nested.strip()
        if thread_id:
            with suppress(Exception):
                override = self.get_thread_model(agent_id, thread_id)
                if override:
                    return override
        with suppress(Exception):
            row = self.get_row(agent_id)
            if row is not None and (row.default_model or "").strip():
                return str(row.default_model).strip()
        return ""

    def _build_harness_config(self, row: AgentRow) -> HarnessAgentConfig:
        """Convert an AgentRow into a HarnessAgentConfig."""
        from ydsz_harness.middleware.bootstrap import bootstrap_marker_exists  # noqa: PLC0415

        from ydsz.infra.agents.workspace.dir import (  # noqa: PLC0415
            harness_workspace_path,
            resolve_workspace_host_path,
            system_files_path_from_config,
        )

        cfg = self._agent_config_dict(row)
        raw = cfg.get("workspace_dir")
        stored = self._repos.agent_repo.get(row.agent_id) is not None
        if isinstance(raw, str) and raw.strip() and stored:
            # Host mkdir may remap an unwritable leftover (e.g. /root/.ydsz-worker/…)
            # and persist the new path; re-read so harness gets that string.
            workspace_dir = self.resolve_workspace_dir(row.agent_id)
            persisted = self.get_config(row.agent_id)
            if persisted:
                cfg = persisted
            raw = cfg.get("workspace_dir")
            if isinstance(raw, str) and raw.strip():
                harness_workspace = harness_workspace_path(raw, cfg)
            else:
                harness_workspace = workspace_dir
        elif isinstance(raw, str) and raw.strip():
            # Unit tests pass an in-memory row that is not in the repo.
            harness_workspace = harness_workspace_path(raw, cfg)
            workspace_dir = resolve_workspace_host_path(raw, cfg)
            workspace_dir.mkdir(parents=True, exist_ok=True)
        else:
            # Legacy / incomplete row: backfill classic host workspace (also
            # lifts profile keys such as skill_package_ids into columns).
            workspace_dir = self.resolve_workspace_dir(row.agent_id)
            harness_workspace = workspace_dir
            persisted = self.get_config(row.agent_id)
            if persisted:
                cfg = persisted

        # -- backend spec + workspace wrapper ----------------------------------
        raw_backend = self._prepare_docker_backend(
            self._backend_spec_for_row(row, cfg=cfg, workspace_dir=workspace_dir), row
        )
        backend = self._prepare_e2b_compat_backend(
            self._prepare_cube_backend(raw_backend, row), row
        )
        if getattr(row, "kind", None) == "managed":
            # The ACP runner is the agent. Reuse the workspace and runner
            # binding; do not assemble the expert tool or bootstrap stack.
            return self._managed_harness_config(
                row,
                cfg=cfg,
                harness_workspace=harness_workspace,
                backend=backend,
            )
        ws = self._backend_workspace_for_row(
            row,
            cfg=cfg,
            workspace_dir=workspace_dir,
            allow_ephemeral_remote=spec_has_ephemeral_sandbox(backend),
        )

        from ydsz.infra.agents.teams import is_team_agent  # noqa: PLC0415

        team_host = is_team_agent(row)

        # -- tools: cron / knowledge / mobile / plugins ----------------------
        cron_tools: list[Any] | None = None
        if not team_host and self._cron_manager is not None:
            from ydsz.infra.cron.tools import build_cronjob_tools  # noqa: PLC0415

            cron_tools = build_cronjob_tools(self._cron_manager)

        from ydsz.infra.knowledge.tools import (  # noqa: PLC0415
            KnowledgeToolServices,
            build_knowledge_tools,
        )

        knowledge_tools: list[Any] = []
        if not team_host:
            knowledge_tools = build_knowledge_tools(KnowledgeToolServices(self))

        mobile_tools: list[Any] = []
        if not team_host and self._config.capabilities.mobile.enabled:
            from contextlib import suppress  # noqa: PLC0415

            from ydsz.infra.control.mobile.tools import build_mobile_tools  # noqa: PLC0415

            def _mobile_workspace_for(agent_id: str) -> Any:
                # Prefer the running agent's workspace — authoritative for
                # docker / ephemeral remote sandboxes; ws is the start-time
                # fallback for the agent being configured here.
                if self._harness_manager is not None:
                    with suppress(Exception):
                        return self._harness_manager.get_agent(agent_id).agent.workspace
                return ws if agent_id == row.agent_id else None

            mobile_tools = build_mobile_tools(
                self._config,
                user_repo=self._repos.user_repo,
                workspace_for=_mobile_workspace_for,
            )

        from ydsz_harness.plugins import PluginRegistry, build_plugin_tools  # noqa: PLC0415

        from ydsz.infra.agents.plugins.plugin_tool_defaults import (  # noqa: PLC0415
            agent_plugin_enabled,
            expand_plugin_tools_default_on,
        )

        global_plugins = (
            self._plugin_manager.global_enabled_map() if self._plugin_manager is not None else {}
        )
        registered = [(reg.plugin_id, reg.name) for reg in PluginRegistry().all_tools()]
        agent_plugins = cfg.get("plugins")
        agent_plugins_map = agent_plugins if isinstance(agent_plugins, dict) else {}
        effective_plugins = dict(global_plugins)
        plugin_tools: list[Any] = []
        if not team_host:
            for plugin in PluginRegistry().list_plugins():
                if not agent_plugin_enabled(agent_plugins_map, plugin.manifest.id):
                    effective_plugins[plugin.manifest.id] = False
            mount_plugins = expand_plugin_tools_default_on(
                agent_plugins_map,
                registered_tools=registered,
                global_plugins=effective_plugins,
            )
            plugin_tools = build_plugin_tools(
                agent_plugins=mount_plugins,
                global_plugins=effective_plugins,
            )
        else:
            for plugin in PluginRegistry().list_plugins():
                effective_plugins[plugin.manifest.id] = False
        # Plugin authors may register tools with non-ASCII (e.g. Chinese) names,
        # which strict LLM tool-name APIs reject. Rewrite them to legal names
        # before binding, keeping the original in the description. Config keys
        # and the plugin-side closures still use the original names.
        from ydsz.infra.agents.plugins.plugin_tool_names import (  # noqa: PLC0415
            extract_original_plugin_label,
            sanitize_plugin_tool_names,
        )

        sanitize_plugin_tool_names(
            plugin_tools,
            reserved={
                str(getattr(t, "name", ""))
                for t in [*(cron_tools or []), *knowledge_tools, *mobile_tools]
            },
        )
        self._plugin_tool_labels[row.agent_id] = {
            str(getattr(tool, "name", "")): label
            for tool in plugin_tools
            if (label := extract_original_plugin_label(str(getattr(tool, "description", "") or "")))
        }
        plugin_middleware = PluginRegistry().build_middleware_chain(
            global_enabled=effective_plugins
        )
        global_policy = self._security.harness_policy()
        agent_override = cfg.get("security") if isinstance(cfg.get("security"), dict) else None
        policy = SecurityPolicy.merge(global_policy, agent_override)

        from ydsz.infra.agents.middleware.binary_read_guard import BinaryReadGuardMiddleware
        from ydsz.infra.agents.middleware.browser_profile import BrowserProfileMiddleware

        # FilesystemGuard + ModelSettings live in ydsz-harness (auto-mounted).
        # BinaryReadGuard stays Ydsz Worker-specific (inbound/attachment product policy).
        # ThreadArtifacts writes workspace paths onto threads after successful tools.
        # WorkspaceImageMaterialize expands path-only vision refs at model-call time.
        # YdszUiOffload stays innermost so every outer middleware observes the
        # slimmed content consistently; it only touches ydsz_ui plugin envelopes,
        # disjoint from the file-tool results ThreadArtifacts cares about.
        # -- middleware chain ---------------------------------------------------
        from ydsz.infra.agents.middleware.computer_use_activity import (  # noqa: PLC0415
            ComputerUseActivityMiddleware,
        )
        from ydsz.infra.agents.middleware.reasoning import ReasoningRequestMiddleware
        from ydsz.infra.agents.middleware.shared_asset_guard import (
            SharedAgentAssetGuardMiddleware,
        )
        from ydsz.infra.agents.middleware.thread_artifacts import ThreadArtifactsMiddleware
        from ydsz.infra.agents.middleware.token_quota import TokenQuotaMiddleware
        from ydsz.infra.agents.middleware.workspace_image import (
            WorkspaceImageMaterializeMiddleware,
        )
        from ydsz.infra.agents.middleware.ydsz_ui_offload import YdszUiOffloadMiddleware
        from ydsz.infra.knowledge.hint import KnowledgeSearchHintMiddleware
        from ydsz.infra.utils.locale import resolve_user_locale  # noqa: PLC0415

        agent_locale = (
            resolve_user_locale(user_repo=self._repos.user_repo, user_id=row.user_id)
            if row.user_id is not None
            else "zh"
        )
        agent_middleware: list[Any] = [
            *plugin_middleware,
            ComputerUseActivityMiddleware(
                agent_name=row.name or row.agent_id,
                locale=agent_locale,
            ),
            TokenQuotaMiddleware(
                policy_repo=self._repos.user_policy_repo,
                usage_repo=self._repos.usage_repo,
            ),
            ReasoningRequestMiddleware(),
            KnowledgeSearchHintMiddleware(),
            BrowserProfileMiddleware(workspace_dir=ws.workspace_dir),
            SharedAgentAssetGuardMiddleware(
                owner_user_id=getattr(row, "user_id", None),
                user_repo=self._repos.user_repo,
                workspace=ws,
            ),
            BinaryReadGuardMiddleware(),
            WorkspaceImageMaterializeMiddleware(workspace=ws),
            ThreadArtifactsMiddleware(
                thread_repo=self._repos.thread_repo,
                workspace_dir=harness_workspace,
                agent_id=row.agent_id,
            ),
            YdszUiOffloadMiddleware(),
        ]

        # -- merged tool list ---------------------------------------------------
        merged_tools: list[Any] = []
        if cron_tools:
            merged_tools.extend(cron_tools)
        merged_tools.extend(knowledge_tools)
        merged_tools.extend(mobile_tools)
        merged_tools.extend(plugin_tools)
        if not team_host:
            from ydsz.infra.agents.octop_api import build_octop_api_tool  # noqa: PLC0415

            merged_tools.append(build_octop_api_tool(self._repos))
        merged_tools.extend(
            shared_memory_tools(row, self._repos.secret_repo, self._repos.agent_repo.get)
        )
        # agent_list / ask_agent: PeerAgentMiddleware (team_enabled=True), not config.tools.

        # -- ACP runners -------------------------------------------------------
        acp_section = cfg.get("acp")
        acp_raw: dict[str, Any] = acp_section if isinstance(acp_section, dict) else {}
        from ydsz.infra.agents.settings.acp import runtime_acp_config

        if team_host:
            acp_raw = {}
            acp_config = runtime_acp_config({})
        else:
            acp_user_id = row.user_id
            if acp_user_id is None:
                acp_user_id = self._connector_user_override.get(row.agent_id)
            runners_dict = (
                self._acp_settings.load_runners(acp_user_id) if acp_user_id is not None else {}
            )
            acp_config = runtime_acp_config(runners_dict)

        # -- prompt + memory bootstrap -----------------------------------------
        system_prompt = row.system_prompt
        memory: tuple[str, ...] | None = None
        if not team_host and not bootstrap_marker_exists(ws):
            system_prompt = None
            memory = ()

        # -- MCP servers -------------------------------------------------------
        mcp_server_configs: dict[str, Any] = {}
        if not team_host:
            uid = self._connector_uid_for(row)
            if uid is not None:
                mcp_server_configs = build_mcp_server_configs_for_user(
                    svc=self._connector_svc,
                    connector_repo=self._repos.connector_repo,
                    user_id=uid,
                    agent_id=row.agent_id,
                    agent_user_id=row.user_id,
                    config=self._config,
                )
            elif row.user_id is None:
                logger.warning(
                    "_build_harness_config agent=%s agent.user_id=NULL and no "
                    "connector_user_override — mcp_server_configs will be empty "
                    "(shared agent needs chat user id)",
                    row.agent_id,
                )

            from ydsz.infra.utils.env_file import (  # noqa: PLC0415
                env_file_path,
                load_env_file,
                overlay_stdio_mcp_configs,
            )

            mcp_server_configs = overlay_stdio_mcp_configs(
                mcp_server_configs,
                load_env_file(env_file_path(self._paths.root)),
            )

        # -- skills dirs -------------------------------------------------------
        skill_dirs: list[str] = []
        plugin_skills_disabled: set[str] = set()
        if not team_host:
            configured_skill_dirs = self._normalize_skills_dir_config(cfg.get("skills"))
            package_skill_dirs = (
                self._resolve_skill_package_dirs(row.agent_id)
                if self._backend_supports_host_skill_packages(
                    backend,
                    workspace_dir=workspace_dir,
                )
                else []
            )
            skill_dirs = configured_skill_dirs + package_skill_dirs
            if self._plugin_manager is not None:
                for plugin_item in self._plugin_manager.list_installed():
                    plugin_id = str(plugin_item.get("id") or "")
                    if plugin_id and (
                        plugin_item.get("enabled", True) is False
                        or not agent_plugin_enabled(agent_plugins_map, plugin_id)
                    ):
                        plugin_skills_disabled.update(
                            self._plugin_manager.plugin_skill_names(plugin_id)
                        )

        from ydsz.infra.agents.workspace.execute_env import (
            inject_agent_execute_env,  # noqa: PLC0415
        )

        backend = inject_agent_execute_env(
            self._prepare_docker_backend(backend, row),
            paths=self._paths,
            row=row,
            workspace_dir=workspace_dir,
            cfg=cfg,
        )
        # OpenSandbox.create is not idempotent — reuse the instance already
        # wrapped by ``ws`` so start does not spawn a second remote sandbox.
        # The same reuse applies when the workspace wrap adapted an older
        # read/ls surface (S3 / Postgres / COS / …) to ReadResult/LsResult.
        from ydsz.infra.backend.compat import (  # noqa: PLC0415
            is_adapted_backend,
            is_remote_backend_spec,
        )

        harness_backend: Any = (
            ws.backend
            if (
                spec_has_remote_sandbox(backend)
                or is_adapted_backend(ws.backend)
                or is_remote_backend_spec(backend)
            )
            else backend
        )

        harness_fields: dict[str, Any] = {}
        if "decision" in _HARNESS_AGENT_CONFIG_FIELDS:
            harness_fields["decision"] = self._decision.harness_config()
        if "on_aux_usage" in _HARNESS_AGENT_CONFIG_FIELDS:
            harness_fields["on_aux_usage"] = self._make_aux_usage_callback(row)

        harness_cfg = HarnessAgentConfig(
            name=_memory_namespace(row.agent_id),
            workspace_dir=harness_workspace,
            system_files_path=system_files_path_from_config(cfg),
            # Memory aux LLM (extraction / promotion) needs a concrete ref; fall
            # back to the same resolution AUTO chat routing uses (active model
            # first, else first usable) — so promotion works whenever chat does.
            # Per-turn AUTO routing is unaffected: the gateway resolves models via
            # ``resolve_explicit_default_model`` directly.
            default_model=(
                self._providers.resolve_explicit_default_model(row, cfg)
                or self._resolve_configured_fallback_model_ref()
            ),
            system_prompt=system_prompt,
            memory=memory,
            backend=harness_backend,  # spec, or live OpenSandbox instance
            mcp_server_configs=mcp_server_configs,
            tools=merged_tools or None,
            middleware=agent_middleware or None,
            bootstrap_enabled=not team_host,
            acp_runners=acp_config.runners,
            acp_delegate_enabled=bool(acp_raw.get("tool_enabled", False)),
            skills_disabled=frozenset(skills_disabled_set(cfg) | plugin_skills_disabled),
            skills_dir=skill_dirs or None,
            default_timezone=self._config.default_timezone,
            media_generation=self._media_generation.harness_config(),
            **harness_fields,
            **_memory_extract_settings(
                cfg,
                is_ref_usable=self._providers.is_model_ref_usable,
                reasoning_for_ref=self._providers.get_model_reasoning_capability,
                global_defaults=self.get_global_memory_defaults(),
            ),
            **memory_backend_from_agent_config(
                cfg, ydsz_config=self._config, workspace_dir=workspace_dir
            ),
        )
        if "tools_disabled" in _HARNESS_AGENT_CONFIG_FIELDS:
            from ydsz.infra.agents.settings.tool_catalog import effective_tools_disabled
            from ydsz.infra.agents.teams import host_tools_disabled

            disabled = effective_tools_disabled(
                cfg,
                registered_plugin_tools=registered,
                global_plugins=global_plugins,
            )
            if team_host:
                disabled = set(host_tools_disabled(disabled))
            harness_cfg.tools_disabled = frozenset(disabled)
        applied = policy.apply_to_config(harness_cfg)
        applied = self._apply_team_host_config(applied, row)
        applied = self._merge_agently_write_interrupts(
            applied, self._connector_uid_for(row) if not team_host else None
        )
        if not team_host:
            from ydsz.infra.agents.octop_api import write_interrupt_on  # noqa: PLC0415

            applied = replace(
                applied,
                interrupt_on={**(applied.interrupt_on or {}), **write_interrupt_on()},
            )
        interrupt_on = apply_session_bypass(applied.interrupt_on, self._hitl_session_store)
        if interrupt_on is not applied.interrupt_on:
            applied = replace(applied, interrupt_on=interrupt_on)
        if applied.model_retry_enabled:
            factory = (
                self._harness_manager.shared_factory if self._harness_manager is not None else None
            )
            get_chat_model = getattr(factory, "get_chat_model", None)
            if callable(get_chat_model):
                from ydsz.infra.agents.middleware.model_failover import (
                    SafeModelFailoverMiddleware,
                )

                retry_middleware: Any = SafeModelFailoverMiddleware(
                    health=self._model_health,
                    candidates=lambda _current_ref, needs_multimodal: (
                        self._providers.list_auto_route_candidates(
                            needs_multimodal=needs_multimodal
                        )
                    ),
                    model_for_ref=get_chat_model,
                    max_retries=applied.model_retry_max_retries,
                    initial_delay=applied.model_retry_initial_delay,
                    max_delay=applied.model_retry_max_delay,
                    on_failure="error",
                )
            else:
                from langchain.agents.middleware import ModelRetryMiddleware

                retry_middleware = ModelRetryMiddleware(
                    max_retries=applied.model_retry_max_retries,
                    initial_delay=applied.model_retry_initial_delay,
                    max_delay=applied.model_retry_max_delay,
                    on_failure="error",
                )

            applied = replace(
                applied,
                model_retry_enabled=False,
                middleware=[
                    retry_middleware,
                    *(applied.middleware or []),
                ],
            )
        return replace(
            applied,
            tool_guard_rules_dir=str(self._tool_guard_rules.rules_dir),
        )

    def _install_team_host_dispatch(self) -> None:
        """Team hosts always enqueue inbox work, even on harness 1.0.8 (default sync)."""
        from ydsz.infra.agents.teams import is_team_agent
        from ydsz.infra.agents.teams.team_manager import wire_host_dispatch

        team = getattr(self._harness_manager, "team", None)
        if team is None:
            return
        proc = self._team_processor
        room = getattr(proc, "teams", proc)
        installer = getattr(room, "install_host_dispatch", None)
        if callable(installer):
            installer(team)
            return
        wire_host_dispatch(
            team,
            is_team=lambda agent_id: is_team_agent(self.get_row(agent_id)),
            stream_peer=getattr(room, "stream_peer_to_room", None)
            or getattr(proc, "stream_team_peer_to_room", None),
            stream_host=getattr(room, "stream_host_followup_to_room", None),
            take_prompt=getattr(room, "take_peer_prompt", None)
            or getattr(proc, "take_team_peer_prompt", None),
        )

    def _agently_write_interrupts(self, user_id: int | None) -> dict[str, Any]:
        from ydsz.infra.connectors.gateway.adapters.agently_cli import write_interrupt_on

        if user_id is None:
            return {}
        return write_interrupt_on(
            [
                inst.mcp_server_name
                for inst in self._repos.connector_repo.list_visible(user_id)
                if inst.kind == "agently-cli" and inst.status == "active"
            ]
        )

    def _merge_agently_write_interrupts(
        self, cfg: HarnessAgentConfig, user_id: int | None
    ) -> HarnessAgentConfig:
        extra = self._agently_write_interrupts(user_id)
        if not extra:
            return cfg
        return replace(cfg, interrupt_on={**(cfg.interrupt_on or {}), **extra})

    def _make_aux_usage_callback(self, row: Any) -> Any:
        """Record token usage emitted by harness background LLM calls."""
        agent_id = row.agent_id
        owner_id = int(row.user_id or 0)

        def _on_aux_usage(event: Any) -> None:
            usage_repo = getattr(self._repos, "usage_repo", None)
            if usage_repo is None or owner_id <= 0:
                return
            raw_usage = getattr(event, "usage", None)
            if not isinstance(raw_usage, dict):
                return
            from ydsz.infra.gateway.process.usage_record import record_turn_usage  # noqa: PLC0415

            source = str(getattr(event, "source", "") or "memory_extract")
            model_ref = str(getattr(event, "model_ref", "") or "").strip()
            response_model = str(getattr(event, "response_model", "") or "").strip()
            thread_id = str(getattr(event, "thread_id", "") or "")
            record_turn_usage(
                usage_repo,
                agent_id=agent_id,
                user_id=owner_id,
                thread_id=thread_id,
                usage={**raw_usage, "model": response_model or model_ref},
                source=source,
            )

        return _on_aux_usage

    def _apply_team_host_config(self, cfg: HarnessAgentConfig, row: Any) -> HarnessAgentConfig:
        from ydsz.infra.agents.teams import host_system_prompt, host_tools_disabled, is_team_agent

        if not is_team_agent(row):
            if "peer_invoke_mode" in _HARNESS_AGENT_CONFIG_FIELDS:
                return replace(cfg, peer_invoke_mode="sync")
            return cfg
        updates: dict[str, Any] = {}
        if "tools_disabled" in _HARNESS_AGENT_CONFIG_FIELDS:
            updates["tools_disabled"] = host_tools_disabled(
                frozenset(getattr(cfg, "tools_disabled", ()) or ())
            )
        if "team_peers" in _HARNESS_AGENT_CONFIG_FIELDS:
            updates["team_peers"] = tuple(self._teams.member_ids(row.agent_id))
        if "peer_invoke_mode" in _HARNESS_AGENT_CONFIG_FIELDS:
            updates["peer_invoke_mode"] = "async"
        if "mcp_server_configs" in _HARNESS_AGENT_CONFIG_FIELDS:
            updates["mcp_server_configs"] = {}
        if "skills_dir" in _HARNESS_AGENT_CONFIG_FIELDS:
            updates["skills_dir"] = None
        if "tools" in _HARNESS_AGENT_CONFIG_FIELDS:
            updates["tools"] = None
        if "subagents_auto_load" in _HARNESS_AGENT_CONFIG_FIELDS:
            updates["subagents_auto_load"] = False
        if "bootstrap_enabled" in _HARNESS_AGENT_CONFIG_FIELDS:
            updates["bootstrap_enabled"] = False
        if "system_prompt" in _HARNESS_AGENT_CONFIG_FIELDS:
            updates["system_prompt"] = host_system_prompt(row, self._repos.user_repo)
        return replace(cfg, **updates) if updates else cfg

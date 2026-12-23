"""GlobalProcessor — ydsz-gateway MessageProcessor; team room lives on TeamManager."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Literal

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from ydsz_gateway.models import (
    InboundMessage,
    MessageEvent,
    MessageEventType,
    TextContent,
)
from ydsz_harness.slash import SlashSink
from ydsz_harness.teams.inbox import InboxMessage
from ydsz_harness.teams.processor import ReplyEvent
from ydsz_harness.teams.util import PeerCall, PeerSession

from ydsz.i18n.domains.stream import format_stream_error
from ydsz.infra.agents.providers.reasoning import reasoning_request_parameters
from ydsz.infra.agents.settings.profile import parse_config_json
from ydsz.infra.agents.teams import is_team_agent
from ydsz.infra.agents.teams.team_manager import (
    TeamManager,
)
from ydsz.infra.agents.teams.team_manager import (
    stamp_team_host_chunk as _maybe_stamp_team_host,
)
from ydsz.infra.errors import YdszError
from ydsz.infra.gateway.cli.events import message_event_to_cli_chunks
from ydsz.infra.gateway.hitl.coordinator import (
    HitlAnswerOutcome,
    HitlChannelCoordinator,
    HitlSlashOutcome,
    HitlStreamContext,
    iter_with_session_auto_approve,
)
from ydsz.infra.gateway.hitl.format import normalize_hitl_request
from ydsz.infra.gateway.hitl.stream_compat import install_harness_hitl_compat
from ydsz.infra.gateway.media.attachment_hints import (
    content_blocks_need_vision,
    inbound_attachments_from_parts,
)
from ydsz.infra.gateway.media.tool_media import (
    enrich_tool_result_for_dashboard,
    enrich_tool_result_with_backend,
    iter_dashboard_attachment_frames,
)
from ydsz.infra.gateway.process.agent_resolve import (
    harness_workspace_for_agent,
    media_backend_for_agent,
)
from ydsz.infra.gateway.process.harness_request import (
    build_content_from_message,
    build_harness_request,
)
from ydsz.infra.gateway.process.message_keys import (
    INBOUND_ATTACHMENTS_KEY,
    chat_type_from_message,
    conversation_api_user_id,
    resolve_user_id_for_message,
    session_key_from_message,
    session_metadata_from_message,
)
from ydsz.infra.gateway.process.stream_project import (
    StreamProjectionState,
    enrich_tool_stream_chunk,
    project_stream,
)
from ydsz.infra.gateway.process.turn import ChatTurn
from ydsz.infra.gateway.process.usage_record import UsageTracker, record_turn_usage
from ydsz.infra.gateway.slash.catalog import HITL_APPROVAL_COMMANDS, spec_for
from ydsz.infra.gateway.slash.ctx import SlashCtx, build_slash_ctx
from ydsz.infra.gateway.slash.parser import parse_slash
from ydsz.infra.gateway.slash.runner import try_handle_slash
from ydsz.infra.history.projection import (
    TurnHistoryTracker,
    message_inputs,
)
from ydsz.infra.history.trajectory.settings import agent_trajectory_enabled
from ydsz.infra.knowledge.default_open import stamp_turn_knowledge_config
from ydsz.infra.users.preferences import (
    get_model_reasoning_from_json,
    get_preferred_model_from_json,
)
from ydsz.infra.utils.locale import resolve_user_locale
from ydsz.infra.utils.turn_failure import log_failed_tool_results, log_turn_failure
from ydsz.infra.utils.ulid import new_ulid

if TYPE_CHECKING:
    from ydsz.infra.agents.manager import AgentManager
    from ydsz.infra.db.repos.agents import AgentRepo
    from ydsz.infra.db.repos.audit import AuditRepo
    from ydsz.infra.db.repos.connectors import ConnectorRepo
    from ydsz.infra.db.repos.users import UserRepo
    from ydsz.infra.gateway.slash.dispatcher import SlashDispatcher
    from ydsz.infra.gateway.threads import ThreadRegistry

logger = logging.getLogger(__name__)
install_harness_hitl_compat()


def call_capture_api(fn: Any, thread_id: str) -> Any:
    """Call a harness capture hook, honoring its arity.

    The hook lives in the external harness package; inspect its signature
    instead of catching TypeError around the call, which would also trap
    unrelated TypeErrors and double-drain the buffer.
    """
    import inspect  # noqa: PLC0415

    params: Mapping[str, inspect.Parameter] | None
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        params = None
    call_mode = "scopeless"
    if params is not None:
        for param in params.values():
            if param.kind is inspect.Parameter.VAR_POSITIONAL:
                call_mode = "positional"
                break
            if param.name == "thread_id" and param.kind is not inspect.Parameter.VAR_KEYWORD:
                call_mode = (
                    "keyword" if param.kind is inspect.Parameter.KEYWORD_ONLY else "positional"
                )
                break
    if call_mode == "positional":
        return fn(thread_id)
    if call_mode == "keyword":
        return fn(thread_id=thread_id)
    return fn()


@dataclass
class _TrajectoryTurn:
    """Scoped trajectory recorder for one console, IM, or cron turn."""

    processor: GlobalProcessor
    agent_id: str
    thread_id: str | None
    enabled: bool
    observed: bool = False

    async def observe(self, chunk: dict[str, Any], *, thread_id: str | None = None) -> None:
        if not self.enabled:
            return
        tid = thread_id or self.thread_id
        if not tid:
            return
        self.thread_id = tid
        self.observed = True
        await self.processor._aobserve_trajectory(
            agent_id=self.agent_id,
            thread_id=tid,
            chunk=chunk,
            enabled=True,
        )

    @property
    def chunk_observer(self) -> Any:
        return self.observe if self.enabled else None

    @property
    def thread_chunk_observer(self) -> Any:
        if not self.enabled:
            return None

        async def _observe(tid: str, chunk: dict[str, Any]) -> None:
            await self.observe(chunk, thread_id=tid)

        return _observe


# Kinds that persist a trajectory row. Token and reasoning chunks only append
# in-memory text; hopping to a thread for each one would delay the stream.
_OFFLOOP_TRAJECTORY_TYPES = frozenset(
    {
        "tool_call_chunk",
        "tool_result",
        "user",
        "context",
        "system",
        "turn",
        "compacted",
        "error",
    }
)


def _inbound_thread_id(msg: InboundMessage) -> str | None:
    """Dashboard turns stamp ``metadata.thread_id``; IM often omits it."""
    raw = (msg.metadata or {}).get("thread_id")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def _card_callback_request_id(msg: InboundMessage) -> tuple[bool, str]:
    """Detect native HITL card click metadata; return ``(is_callback, request_id)``."""
    meta = msg.metadata if isinstance(msg.metadata, dict) else {}
    interaction = meta.get("interaction")
    is_card_callback = isinstance(interaction, dict) or bool(meta.get("ydsz_hitl_card_callback"))
    if not is_card_callback:
        return False, ""
    request_id = str(
        (interaction.get("request_id") if isinstance(interaction, dict) else None)
        or meta.get("ydsz_hitl_request_id")
        or ""
    ).strip()
    return True, request_id


def _stream_error(exc: Exception, locale: str) -> tuple[str, str | None]:
    if isinstance(exc, YdszError):
        return exc.localized_message(locale), exc.code.value
    return format_stream_error(exc, locale), None


def _overwrite_last_user_text(request: dict[str, Any], text: str) -> None:
    """Replace the latest user-turn body without rebuilding the harness request."""
    messages = request.get("messages")
    if not isinstance(messages, list) or not messages:
        return
    last = messages[-1]
    if isinstance(last, dict):
        last["content"] = text
        return
    extra = getattr(last, "additional_kwargs", None)
    kwargs = dict(extra) if isinstance(extra, dict) else {}
    messages[-1] = HumanMessage(content=text, additional_kwargs=kwargs)


class _MessageEventSink(SlashSink):
    def __init__(self) -> None:
        self.events: list[MessageEvent] = []

    async def text(self, line: str) -> None:
        self.events.append(
            MessageEvent(type=MessageEventType.MESSAGE, content=[TextContent(text=line)])
        )

    async def complete(self) -> None:
        pass


@dataclass(frozen=True)
class _ResolvedModelRoute:
    model_ref: str | None
    automatic: bool


class GlobalProcessor:
    """Routes InboundMessages by ``tenant_id`` to the correct HarnessAgent."""

    def __init__(
        self,
        *,
        agent_manager: AgentManager,
        thread_registry: ThreadRegistry,
        audit_repo: AuditRepo,
        agent_repo: AgentRepo,
        user_repo: UserRepo,
        connector_repo: ConnectorRepo,
        knowledge_repo: Any | None = None,
        settings_repo: Any | None = None,
        provider_repo: Any | None = None,
        dispatcher: SlashDispatcher,
        usage_repo: Any | None = None,
        thread_message_repo: Any | None = None,
        gateway: Any | None = None,
        hitl: HitlChannelCoordinator | None = None,
        trajectory_service: Any | None = None,
        history_archive: Any | None = None,
    ) -> None:
        self._agent_manager = agent_manager
        self._thread_registry = thread_registry
        self._audit_repo = audit_repo
        self._agent_repo = agent_repo
        self._user_repo = user_repo
        self._connector_repo = connector_repo
        self._knowledge_services = (
            SimpleNamespace(
                knowledge_repo=knowledge_repo,
                settings_repo=settings_repo,
                provider_repo=provider_repo,
            )
            if knowledge_repo is not None and settings_repo is not None
            else None
        )
        self._dispatcher = dispatcher
        self._usage_repo = usage_repo
        self._thread_message_repo = thread_message_repo
        self._gateway = gateway
        self._hitl = hitl or HitlChannelCoordinator()
        self._trajectory_service = trajectory_service
        self._history_archive = history_archive
        self._chat_turns: dict[str, ChatTurn] = {}
        self.teams = TeamManager(
            agent_manager=agent_manager,
            thread_registry=thread_registry,
            user_repo=user_repo,
            thread_message_repo=thread_message_repo,
            gateway=gateway,
            hitl_coordinator=self._hitl,
        )

    async def _begin_history(
        self, agent_id: str, thread_id: str, request: dict[str, Any], *, resume: bool = False
    ) -> TurnHistoryTracker:
        from ydsz.infra.history.recorder import RecordingTracker  # noqa: PLC0415

        archive = self._history_archive
        if archive is None:
            return TurnHistoryTracker.from_request(request)
        anchor = None
        segments = await asyncio.to_thread(archive.store.segments, thread_id)
        if archive.enabled and not segments and not resume:
            # Pin the pre-switch checkpoint only for legacy threads lacking a
            # usable projection. Do not load or rewrite their message bodies.
            status = await asyncio.to_thread(archive.messages.projection_status, thread_id)
            if status != "ready":
                harness = self._agent_manager.get_agent(agent_id)
                state = await harness.graph.aget_state({"configurable": {"thread_id": thread_id}})
                if state is not None and getattr(state, "next", False):
                    return TurnHistoryTracker.from_request(request)
                checkpoint_config = getattr(state, "config", None)
                if checkpoint_config and checkpoint_config.get("configurable", {}).get(
                    "checkpoint_id"
                ):
                    anchor = {"checkpoint_config": checkpoint_config}
                elif getattr(state, "values", {}).get("messages"):
                    raise ValueError("Cannot pin the legacy history boundary")
        turn = await asyncio.to_thread(
            archive.begin, agent_id, thread_id, anchor=anchor, resume=resume
        )
        if turn is None:
            return TurnHistoryTracker.from_request(request)
        try:
            tracker = await asyncio.to_thread(
                RecordingTracker, archive, turn, list(request.get("messages") or [])
            )
            await tracker.flush()
            return tracker
        except BaseException:
            try:
                await asyncio.to_thread(
                    archive.finish, turn["id"], "failed", error="initial_capture_failed"
                )
            except Exception:
                logger.exception("failed to finalize history initialization thread=%s", thread_id)
            raise

    async def _finish_history(self, tracker: TurnHistoryTracker, *, completed: bool) -> None:
        from ydsz.infra.history.recorder import RecordingTracker  # noqa: PLC0415

        if isinstance(tracker, RecordingTracker):
            if tracker.turn["format"] == "legacy" and completed and not tracker.paused:
                return  # Finalize only after the legacy append commits.
            await tracker.finish(completed=completed)

    async def _complete_resumed_history(
        self, thread_id: str, tracker: TurnHistoryTracker, *, completed: bool
    ) -> None:
        try:
            if completed:
                await self._record_turn_history(thread_id, tracker)
        finally:
            await self._finish_history(tracker, completed=completed)

    @property
    def hitl_coordinator(self) -> HitlChannelCoordinator:
        return self._hitl

    def replace_thread_message_repo(self, repo: Any) -> None:
        """Rebind projection writes after a control-plane restore."""
        self._thread_message_repo = repo
        self.teams.replace_thread_message_repo(repo)

    def _agent_trajectory_enabled(self, agent_id: str, row: Any | None = None) -> bool:
        if self._trajectory_service is None:
            return False
        agent_row = row if row is not None else self._agent_repo.get(agent_id)
        if agent_row is None:
            return False
        return agent_trajectory_enabled(parse_config_json(getattr(agent_row, "config_json", None)))

    def _observe_trajectory(
        self,
        *,
        agent_id: str,
        thread_id: str,
        chunk: dict[str, Any],
        enabled: bool | None = None,
    ) -> None:
        if enabled is False:
            return
        if enabled is None and not self._agent_trajectory_enabled(agent_id):
            return
        service = self._trajectory_service
        if service is None:
            return
        try:
            service.observe_chunk(agent_id, thread_id, chunk)
        except Exception:
            logger.exception(
                "trajectory observe_chunk failed agent=%s thread=%s",
                agent_id,
                thread_id,
            )

    def _finish_trajectory(
        self,
        *,
        thread_id: str,
        usage: dict[str, Any] | None = None,
        enabled: bool | None = None,
    ) -> None:
        if enabled is False:
            return
        service = self._trajectory_service
        if service is None:
            return
        try:
            service.finish_turn(thread_id, usage)
        except Exception:
            record_failure = getattr(service, "record_failure", None)
            if callable(record_failure):
                record_failure(thread_id)
            logger.exception("trajectory finish_turn failed thread=%s", thread_id)

    async def _offloop(self, fn: Any, *args: Any, **kwargs: Any) -> Any:
        """Run a synchronous trajectory/store call off the event loop."""
        service = getattr(self, "_trajectory_service", None)
        bind = getattr(getattr(service, "_bus", None), "bind_loop", None)
        if callable(bind):
            bind()
        return await asyncio.to_thread(fn, *args, **kwargs)

    async def _aobserve_trajectory(
        self,
        *,
        agent_id: str,
        thread_id: str,
        chunk: dict[str, Any],
        enabled: bool | None = None,
    ) -> None:
        kind = chunk.get("type")
        pending_prompt = thread_id in getattr(self, "_pending_system_prompt", ())
        offloop = pending_prompt or (isinstance(kind, str) and kind in _OFFLOOP_TRAJECTORY_TYPES)
        if not offloop:
            self._observe_trajectory(
                agent_id=agent_id,
                thread_id=thread_id,
                chunk=chunk,
                enabled=enabled,
            )
            return
        await self._offloop(
            self._observe_trajectory,
            agent_id=agent_id,
            thread_id=thread_id,
            chunk=chunk,
            enabled=enabled,
        )

    async def _afinish_trajectory(
        self,
        *,
        thread_id: str,
        usage: dict[str, Any] | None = None,
        enabled: bool | None = None,
    ) -> None:
        await self._offloop(
            self._finish_trajectory,
            thread_id=thread_id,
            usage=usage,
            enabled=enabled,
        )

    @asynccontextmanager
    async def trajectory_turn(
        self,
        *,
        agent_id: str,
        thread_id: str | None = None,
        agent_row: Any | None = None,
        usage_tracker: Any | None = None,
        user_content: str | None = None,
        source: str | None = None,
        request: dict[str, Any] | None = None,
        meta: dict[str, Any] | None = None,
        finish_only_if_observed: bool = False,
    ) -> AsyncIterator[_TrajectoryTurn]:
        enabled = self._agent_trajectory_enabled(agent_id, agent_row)
        turn = _TrajectoryTurn(
            processor=self,
            agent_id=agent_id,
            thread_id=thread_id,
            enabled=enabled,
        )
        if enabled and thread_id and user_content is not None and request is not None:
            turn_id = (request.get("metadata") or {}).get("ydsz_turn_id")
            await self._aobserve_trajectory(
                agent_id=agent_id,
                thread_id=thread_id,
                chunk={
                    "type": "user",
                    "turn_id": turn_id,
                    "content": user_content,
                    "source": source or "",
                },
                enabled=True,
            )
            running = self._chat_turns.get(thread_id)
            if running and running.id == turn_id and not running.announced:
                running.announced = True
                await self._aobserve_trajectory(
                    agent_id=agent_id,
                    thread_id=thread_id,
                    chunk=running.event(),
                    enabled=True,
                )
            await self._observe_turn_start_context(
                agent_id=agent_id,
                thread_id=thread_id,
                request=request,
                meta=meta or {},
                phase="context",
                trajectory_enabled=True,
            )
        try:
            yield turn
        finally:
            if enabled and turn.thread_id and (not finish_only_if_observed or turn.observed):
                usage = getattr(usage_tracker, "usage", None) if usage_tracker is not None else None
                await self._afinish_trajectory(
                    thread_id=turn.thread_id,
                    usage=usage,
                    enabled=True,
                )

    async def _observe_turn_start_context(
        self,
        *,
        agent_id: str,
        thread_id: str,
        request: dict[str, Any],
        meta: dict[str, Any],
        phase: Literal["system", "context"] = "context",
        trajectory_enabled: bool | None = None,
    ) -> None:
        """Emit SYSTEM / CONTEXT from harness injection sources of truth."""
        if trajectory_enabled is False:
            return
        if trajectory_enabled is None and not self._agent_trajectory_enabled(agent_id):
            return
        service = self._trajectory_service
        if service is None:
            return
        try:
            from ydsz.infra.history.trajectory.turn_context import (  # noqa: PLC0415
                build_turn_start_chunks,
                filter_turn_skill_names,
            )

            include_system = phase == "system" and not bool(service.has_kind(thread_id, "system"))
            system_prompt = self._trajectory_system_prompt(agent_id) if phase == "system" else None
            workspace_files: list[str] = []
            skills: list[str] | None = None
            skills_filter_present = False
            mcp_names: list[str] | None = None
            if phase == "context":
                workspace_files = await self._trajectory_workspace_files(agent_id)
                skills_filter_present = "skills" in request or "skills" in meta
                turn_skills: list[str] | None = None
                if "skills" in request and isinstance(request.get("skills"), list):
                    turn_skills = [str(x) for x in request["skills"]]
                elif "skills" in meta and isinstance(meta.get("skills"), list):
                    turn_skills = [str(x) for x in meta["skills"]]
                enabled = await self._trajectory_enabled_skill_names(agent_id)
                if enabled is not None:
                    skills = filter_turn_skill_names(
                        enabled,
                        turn_skills=turn_skills,
                        skills_filter_present=skills_filter_present,
                    )
                mcp_names = _mcp_server_names(request.get("mcp_servers"))
            for chunk in build_turn_start_chunks(
                include_system=include_system,
                system_prompt=system_prompt,
                workspace_files=workspace_files,
                skills=skills,
                mcp_servers=mcp_names,
                skills_filter_present=skills_filter_present,
            ):
                self._observe_trajectory(
                    agent_id=agent_id,
                    thread_id=thread_id,
                    chunk=chunk,
                    enabled=True,
                )
        except Exception:
            logger.exception(
                "trajectory turn-start context failed agent=%s thread=%s",
                agent_id,
                thread_id,
            )

    def _trajectory_system_prompt(self, agent_id: str) -> str | None:
        """Live harness config prompt — same string the graph was compiled with."""
        try:
            agent = self._agent_manager.get_agent(agent_id)
            prompt = getattr(getattr(agent, "_config", None), "system_prompt", None)
            if isinstance(prompt, str) and prompt.strip():
                return prompt
        except Exception:
            logger.debug(
                "trajectory live system_prompt unavailable agent=%s",
                agent_id,
                exc_info=True,
            )
        row = self._agent_repo.get(agent_id)
        if row is not None and isinstance(row.system_prompt, str) and row.system_prompt.strip():
            return row.system_prompt
        return None

    async def _trajectory_enabled_skill_names(self, agent_id: str) -> list[dict[str, str]] | None:
        """Enabled skills from harness catalog (SoT for prompt skill section)."""
        try:
            agent = self._agent_manager.get_agent(agent_id)
            summaries = await agent.list_skill_summaries()
        except Exception:
            logger.debug(
                "trajectory skill catalog unavailable agent=%s",
                agent_id,
                exc_info=True,
            )
            return None
        rows: list[dict[str, str]] = []
        seen: set[str] = set()
        for row in summaries:
            if not isinstance(row, dict) or not row.get("enabled", True):
                continue
            name = str(row.get("name") or row.get("slug") or "").strip()
            slug = str(row.get("slug") or "").strip()
            if not name or name in seen:
                continue
            seen.add(name)
            item = {"name": name}
            if slug:
                item["slug"] = slug
            rows.append(item)
        return rows

    async def _trajectory_workspace_files(self, agent_id: str) -> list[str]:
        """Return existing harness memory paths without duplicating their contents."""
        from ydsz.infra.history.trajectory.turn_context import memory_file_order  # noqa: PLC0415

        workspace = harness_workspace_for_agent(self._agent_manager, agent_id)
        if workspace is None:
            return []
        out: list[str] = []
        for name in memory_file_order():
            try:
                exists = await workspace.aexists(name)
            except Exception:
                logger.debug(
                    "trajectory workspace exists failed agent=%s path=%s",
                    agent_id,
                    name,
                    exc_info=True,
                )
                continue
            if not exists:
                continue
            out.append(name)
        return out

    # -- TeamProcessor (delegates to TeamManager) ------------------------------

    async def prepare_peer_session(self, call: PeerCall) -> PeerSession | None:
        return await self.teams.prepare_peer_session(call)

    async def record_peer_turn(
        self,
        call: PeerCall,
        thread_id: str,
        result: dict[str, Any],
    ) -> None:
        await self.teams.record_peer_turn(call, thread_id, result)

    def compose_followup(
        self,
        msg: InboxMessage,
        *,
        result_text: str | None,
        error_text: str | None,
    ) -> str:
        return self.teams.compose_followup(msg, result_text=result_text, error_text=error_text)

    async def on_reply(self, event: ReplyEvent) -> None:
        await self.teams.on_reply(event)

    def _slash_ctx(
        self,
        *,
        agent_id: str,
        user_id: int,
        channel_type: str,
        session_key: str,
        metadata: dict[str, Any] | None = None,
    ) -> SlashCtx:
        return build_slash_ctx(
            gateway=self._gateway,
            thread_registry=self._thread_registry,
            agent_repo=self._agent_repo,
            connector_repo=self._connector_repo,
            user_repo=self._user_repo,
            agent_manager=self._agent_manager,
            usage_repo=self._usage_repo,
            agent_id=agent_id,
            user_id=user_id,
            channel_type=channel_type,
            session_key=session_key,
            metadata=metadata,
            paths=self._agent_manager.paths,
            default_timezone=self._agent_manager.ydsz_config.default_timezone,
        )

    @staticmethod
    def _model_ref_from_meta(
        thread_model: str | None,
        meta: dict[str, Any] | None,
        sticky_model: str | None = None,
    ) -> str | None:
        meta_model = (meta or {}).get("model")
        # Explicit composer choice wins, followed by its persisted conversation
        # value. The legacy /model override remains supported at lower priority.
        model_ref = meta_model or sticky_model or thread_model
        if isinstance(model_ref, str):
            stripped = model_ref.strip()
            return stripped or None
        return None

    def _resolve_harness_model(
        self,
        agent_id: str,
        thread_id: str,
        meta: dict[str, Any] | None,
        *,
        needs_multimodal: bool,
        user_id: int = 0,
    ) -> str | None:
        return self._resolve_harness_model_route(
            agent_id,
            thread_id,
            meta,
            needs_multimodal=needs_multimodal,
            user_id=user_id,
        ).model_ref

    def _resolve_harness_model_route(
        self,
        agent_id: str,
        thread_id: str,
        meta: dict[str, Any] | None,
        *,
        needs_multimodal: bool,
        user_id: int = 0,
    ) -> _ResolvedModelRoute:
        """Per-turn ``model`` for harness requests.

        - Expert AUTO (no ``default_model`` on row): omit ``model`` → harness routes.
        - Expert default set: pass default (or slash/thread / dashboard override).
        - Stale overrides (deleted / disabled catalog refs) are dropped so routing
          falls through to a usable expert default or harness AUTO.
        - When a model is passed and the turn needs vision, upgrade to a vision ref.
        """
        providers = self._agent_manager.providers
        thread_model = self._agent_manager.get_thread_model(agent_id, thread_id)
        thread_row = self._thread_registry.get_thread(thread_id)
        model_ref = self._model_ref_from_meta(
            thread_model,
            meta,
            thread_row.model_ref if thread_row is not None else None,
        )
        automatic = False
        if model_ref and not providers.is_model_ref_usable(model_ref):
            model_ref = None
        if not model_ref:
            row = self._agent_repo.get(agent_id)
            if row is not None:
                model_ref = providers.resolve_explicit_default_model(
                    row,
                    self._agent_manager.get_config(agent_id),
                )
        if not model_ref:
            user_row = self._user_repo.get(user_id)
            preferred = get_preferred_model_from_json(
                user_row.preferences_json if user_row is not None else None
            )
            if preferred and self._agent_manager.is_auto_route_model_available(preferred):
                model_ref = preferred
                automatic = True
        if not model_ref:
            fallback = self._agent_manager.resolve_fallback_model_ref()
            model_ref = fallback.strip() if isinstance(fallback, str) and fallback.strip() else None
            automatic = model_ref is not None
        if not model_ref:
            return _ResolvedModelRoute(None, automatic=True)
        resolved = providers.resolve_model_for_multimodal_turn(
            model_ref,
            needs_multimodal=needs_multimodal,
        )
        if resolved != model_ref:
            automatic = True
        return _ResolvedModelRoute(resolved, automatic=automatic)

    def _resolve_reasoning_overrides(
        self,
        *,
        user_id: int,
        thread_id: str,
        model_ref: str | None,
        meta: dict[str, Any] | None,
    ) -> dict[str, Any]:
        if not model_ref:
            return {}
        capability = self._agent_manager.providers.get_model_reasoning_capability(model_ref)
        if capability is None:
            return {}
        thread = self._thread_registry.get_thread(thread_id)
        user_row = self._user_repo.get(user_id)
        user_prefs = get_model_reasoning_from_json(
            user_row.preferences_json if user_row is not None else None
        )
        user_pref = user_prefs.get(model_ref)
        raw_mode = (meta or {}).get("reasoning_mode")
        raw_effort = (meta or {}).get("reasoning_effort")
        mode = (
            str(raw_mode)
            if raw_mode in ("auto", "enabled", "disabled")
            else thread.reasoning_mode
            if thread is not None and thread.reasoning_mode
            else user_pref.mode
            if user_pref is not None
            else None
        )
        effort = (
            str(raw_effort).strip().lower()
            if isinstance(raw_effort, str) and raw_effort.strip()
            else thread.reasoning_effort
            if thread is not None and thread.reasoning_effort
            else user_pref.effort
            if user_pref is not None
            else None
        )
        return reasoning_request_parameters(capability, mode=mode, effort=effort)

    # -- IM channel entry (MessageEvent stream) --------------------------------

    async def __call__(self, msg: InboundMessage) -> AsyncIterator[MessageEvent]:
        from ydsz.infra.metrics import METRICS  # noqa: PLC0415

        METRICS.inc("messages_total")
        METRICS.inc("channel_messages_total")

        agent_id = msg.tenant_id or ""
        if not agent_id:
            yield MessageEvent.error_event("No agent (tenant_id) specified")
            yield MessageEvent.completed()
            return

        agent_row = self._agent_repo.get(agent_id)
        user_id = resolve_user_id_for_message(
            msg,
            agent_owner_id=agent_row.user_id if agent_row is not None else None,
        )
        session_key = session_key_from_message(msg, agent_id=agent_id)
        channel_type = msg.channel_type or "unknown"
        im_meta = session_metadata_from_message(msg)

        cmd = parse_slash(msg.text)
        locale = resolve_user_locale(
            user_repo=self._user_repo,
            user_id=user_id,
            channel_type=channel_type,
            metadata=msg.metadata,
        )
        if cmd is not None and cmd.name in HITL_APPROVAL_COMMANDS:
            usage_tracker = UsageTracker()
            slash_outcome = HitlSlashOutcome()
            async for ev in self._hitl.iter_slash_resolution(
                cmd,
                self._slash_ctx(
                    agent_id=agent_id,
                    user_id=user_id,
                    channel_type=channel_type,
                    session_key=session_key,
                    metadata=msg.metadata,
                ),
                agent_manager=self._agent_manager,
                locale=locale,
                usage_tracker=usage_tracker,
                outcome=slash_outcome,
                history_factory=self._begin_history,
                history_finalize=self._complete_resumed_history,
                member_hitl=self.teams.deliver_member_hitl,
            ):
                yield ev
            if slash_outcome.completed_turn:
                thread_id = self._thread_registry.get_bound_thread_id(session_key)
                if thread_id is None:
                    thread_id = await self._thread_registry.get_or_create_by_key(
                        session_key=session_key,
                        agent_id=agent_id,
                        user_id=user_id,
                        channel_type=channel_type,
                        channel_channel_id=msg.channel_id or None,
                        channel_metadata=im_meta,
                    )
                if thread_id:
                    self._touch_thread_after_turn(thread_id, msg.text)
                    if usage_tracker.usage:
                        self._record_turn_usage(
                            agent_id=agent_id,
                            user_id=user_id,
                            thread_id=thread_id,
                            usage=usage_tracker.usage,
                        )
            yield MessageEvent.completed()
            return

        # An open ``ask_user_question`` pause turns the user's next message into
        # the answer for that paused turn instead of starting a new one.
        if cmd is None and msg.text.strip():
            active_thread_id = _inbound_thread_id(msg) or self._thread_registry.get_bound_thread_id(
                session_key
            )
            is_card_callback, card_req_id = _card_callback_request_id(msg)
            if is_card_callback:
                ask_record, stale_card = self._hitl.resolve_ask_card_callback(
                    session_key,
                    request_id=card_req_id,
                    agent_id=agent_id,
                    user_id=user_id,
                    thread_id=active_thread_id,
                )
                if stale_card:
                    from ydsz.i18n.domains.slash import tr as slash_tr  # noqa: PLC0415

                    yield MessageEvent.text(slash_tr("hitl.expired", locale))
                    yield MessageEvent.completed()
                    return
            else:
                ask_record = self._hitl.resolve_ask_pending(
                    session_key,
                    agent_id=agent_id,
                    user_id=user_id,
                    thread_id=active_thread_id,
                )
            if ask_record is not None:
                usage_tracker = UsageTracker()
                history_tracker = await self._begin_history(
                    agent_id, ask_record.thread_id, {}, resume=True
                )
                answer_outcome = HitlAnswerOutcome()
                try:
                    async for ev in self._hitl.iter_answer_resolution(
                        ask_record,
                        msg.text,
                        agent_manager=self._agent_manager,
                        locale=locale,
                        usage_tracker=usage_tracker,
                        history_tracker=history_tracker,
                        outcome=answer_outcome,
                        member_hitl=self.teams.deliver_member_hitl,
                    ):
                        yield ev
                finally:
                    from ydsz.infra.history.recorder import RecordingTracker  # noqa: PLC0415

                    if (
                        isinstance(history_tracker, RecordingTracker)
                        and answer_outcome.awaiting_more
                    ):
                        history_tracker.paused = True
                    await self._finish_history(
                        history_tracker, completed=answer_outcome.completed_turn
                    )
                if answer_outcome.completed_turn:
                    self._touch_thread_after_turn(ask_record.thread_id, msg.text)
                    if usage_tracker.usage:
                        self._record_turn_usage(
                            agent_id=agent_id,
                            user_id=user_id,
                            thread_id=ask_record.thread_id,
                            usage=usage_tracker.usage,
                        )
                    await self._record_turn_history(ask_record.thread_id, history_tracker)
                yield MessageEvent.completed()
                return

        if cmd is not None:
            sink = _MessageEventSink()
            handled = await self._dispatcher.handle(
                cmd,
                self._slash_ctx(
                    agent_id=agent_id,
                    user_id=user_id,
                    channel_type=channel_type,
                    session_key=session_key,
                    metadata=msg.metadata,
                ),
                sink,
            )
            for ev in sink.events:
                yield ev
            if handled:
                yield MessageEvent.completed()
                return

        thread_id = await self._thread_registry.get_or_create_by_key(
            session_key=session_key,
            agent_id=agent_id,
            user_id=user_id,
            channel_type=channel_type,
            channel_channel_id=msg.channel_id or None,
            channel_metadata=im_meta,
        )

        media_backend = media_backend_for_agent(self._agent_manager, agent_id)
        content = await build_content_from_message(
            msg,
            media_backend=media_backend,
            locale=locale,
        )
        model_route = self._resolve_harness_model_route(
            agent_id,
            thread_id,
            None,
            user_id=user_id,
            needs_multimodal=content_blocks_need_vision(content),
        )
        model_ref = model_route.model_ref
        mcp_servers = await self._resolve_turn_mcp_servers(
            agent_id=agent_id,
            user_id=user_id,
            explicit=None,
            apply_defaults=True,
            raise_on_failure=False,
        )
        message_kwargs: dict[str, Any] = {}
        attachments = inbound_attachments_from_parts(msg.content)
        if attachments:
            message_kwargs[INBOUND_ATTACHMENTS_KEY] = attachments
        if mcp_servers:
            from ydsz.infra.gateway.process.message_keys import (  # noqa: PLC0415
                COMPOSER_CTX_KEY,
                build_composer_context,
            )

            row = self._agent_repo.get(agent_id)
            default_model = (row.default_model if row is not None else None) or None
            composer = build_composer_context(
                mcp_servers=mcp_servers,
                skills=None,
                target_agent_ids=None,
                model_ref=model_ref,
                default_model=default_model,
            )
            if composer:
                message_kwargs[COMPOSER_CTX_KEY] = composer
        request = build_harness_request(
            thread_id=thread_id,
            user_id=user_id,
            agent_id=agent_id,
            session_key=session_key,
            source=f"{msg.channel_type}/{msg.channel_id}",
            content=content,
            model=model_ref,
            auto_route=model_route.automatic,
            message_kwargs=message_kwargs or None,
            api_user_id=conversation_api_user_id(msg),
        )
        self.teams.stamp_host_runtime(request, agent_id)
        self._attach_turn_knowledge_config(
            request,
            user_id=user_id,
            is_admin=False,
            explicit_ids=None,
            locale=locale,
            agent_id=agent_id,
        )
        request = self._stamp_turn_conversation_mode(
            request,
            agent_id=agent_id,
            thread_id=thread_id,
            meta=None,
            user_text=msg.text,
            mcp_servers=mcp_servers,
            locale=locale,
        )
        request = self._enforce_group_tool_policy(request, agent_row=agent_row, msg=msg)

        yield MessageEvent.typing()
        stream_ok = False
        hitl_paused = False
        failure_saved = False
        usage_tracker = UsageTracker()
        history_tracker = await self._begin_history(agent_id, thread_id, request)
        projection_state = StreamProjectionState()
        try:
            async for ev in project_stream(
                self._agent_manager,
                agent_id,
                request,
                media_backend=media_backend,
                usage_tracker=usage_tracker,
                history_tracker=history_tracker,
                locale=locale,
                projection_state=projection_state,
                hitl_coordinator=self._hitl,
                hitl_ctx=HitlStreamContext(
                    thread_id=thread_id,
                    agent_id=agent_id,
                    user_id=user_id,
                    session_key=session_key,
                    channel_type=channel_type,
                ),
            ):
                yield ev
            stream_ok = True
            hitl_paused = projection_state.hitl_paused
        except Exception as exc:
            await self._record_stream_error(
                user_id=user_id, agent_id=agent_id, thread_id=thread_id, exc=exc
            )
            message, error_code = _stream_error(exc, locale)
            if error_code:
                message = f"[{error_code}] {message}"
            history_tracker.observe(
                {
                    "type": "error",
                    "message": message,
                    **({"error_code": error_code} if error_code else {}),
                }
            )
            await self._persist_incomplete_turn(thread_id, history_tracker, title_source=msg.text)
            failure_saved = True
            yield MessageEvent.error_event(message)
        else:
            if stream_ok and not hitl_paused:
                self._touch_thread_after_turn(thread_id, msg.text)
                self._record_turn_usage(
                    agent_id=agent_id,
                    user_id=user_id,
                    thread_id=thread_id,
                    usage=usage_tracker.usage,
                )
                await self._record_turn_history(thread_id, history_tracker)
                hint = self._plan_ready_hint(thread_id, locale)
                if hint:
                    yield MessageEvent(
                        type=MessageEventType.MESSAGE,
                        content=[TextContent(text=hint)],
                    )
        finally:
            if not failure_saved and (not stream_ok and not hitl_paused):
                await self._persist_incomplete_turn(
                    thread_id, history_tracker, title_source=msg.text
                )
            elif not failure_saved:
                await self._finish_history(history_tracker, completed=stream_ok and not hitl_paused)
        yield MessageEvent.completed()

    def cancel_agent_stream(self, agent_id: str, thread_id: str) -> None:
        """Signal the harness to stop the active stream (mid-turn steer preemption).

        The stream iterator ends cleanly (no error chunk); state stays at the
        last completed superstep checkpoint.
        """
        if self._agent_manager is not None:
            self._agent_manager.cancel_stream(agent_id, thread_id)
        self.mark_turn_stopped(thread_id)

    async def _begin_chat(
        self,
        agent_id: str,
        thread_id: str,
        user_id: int,
        *,
        turn_id: str = "",
        resume: str = "",
    ) -> ChatTurn:
        """Open (or re-open) the per-thread turn record used for resume."""
        active = self._chat_turns.get(thread_id)
        if active is not None and active.id == turn_id:
            return active
        row = await asyncio.to_thread(self._thread_registry.get_thread, thread_id)
        expected = getattr(row, "last_turn_json", None)
        turn = ChatTurn(
            turn_id or new_ulid(),
            agent_id,
            thread_id,
            user_id,
            expected if isinstance(expected, str) else None,
        )
        if resume:
            previous = json.loads(turn.expected or "{}")
            if (
                active
                or previous.get("id") != resume
                or previous.get("_owner") != user_id
                or not previous.get("can_resume")
                or not previous.get("_checkpoint")
            ):
                raise ValueError("No matching resumable turn")
            turn.recovery.update(
                resume_checkpoint=previous["_checkpoint"],
                resume_scope=previous.get("_scope"),
            )
            turn.result["resume_of_turn_id"] = resume
        self._chat_turns[thread_id] = turn
        try:
            await self._turn_progress(turn, emit=bool(resume))
        except BaseException:
            self._chat_turns.pop(thread_id, None)
            raise
        return turn

    async def _turn_progress(self, turn: ChatTurn, *, emit: bool = True) -> None:
        save = getattr(self._thread_registry, "save_turn", None)
        if callable(save):
            data = turn.encode()
            if not await asyncio.to_thread(save, turn.thread_id, turn.id, data, turn.expected):
                raise ValueError("Thread changed while processing turn")
            turn.expected = data
        if not emit:
            return
        self._observe_trajectory(
            agent_id=turn.agent_id,
            thread_id=turn.thread_id,
            chunk=turn.event(),
        )

    def mark_turn_stopped(self, thread_id: str) -> None:
        turn = self._chat_turns.get(thread_id)
        if turn:
            turn.stopped = True
            turn.recovery["stopped"] = True

    def turn_outcome(self, thread_id: str) -> dict[str, Any] | None:
        """Public projection of the last persisted turn for this thread."""
        row = self._thread_registry.get_thread(thread_id)
        return getattr(row, "last_turn", None) if row is not None else None

    async def finish_chat(
        self,
        thread_id: str,
        turn_id: str,
        error: Exception | None = None,
        *,
        paused: bool = False,
    ) -> dict[str, Any] | None:
        """Close the turn record, persisting the outcome and ledger row once."""
        turn = self._chat_turns.get(thread_id)
        if not turn or turn.id != turn_id or turn.finished:
            return None
        if paused and error is None and not turn.stopped:
            turn.paused = True
            turn.result["phase"] = "waiting_approval"
            await self._turn_progress(turn)
        else:
            turn.finish(error)
            self._chat_turns.pop(thread_id, None)
            if self._usage_repo is not None and turn.expected is not None:
                await asyncio.to_thread(
                    self._record_turn_usage,
                    agent_id=turn.agent_id,
                    user_id=turn.user_id,
                    thread_id=thread_id,
                    usage=turn.usage.usage,
                    outcome=turn.result,
                    expected_turn=turn.expected,
                )
                self._observe_trajectory(
                    agent_id=turn.agent_id,
                    thread_id=thread_id,
                    chunk=turn.event(),
                )
            else:
                await self._turn_progress(turn)
                if turn.usage.usage:
                    await asyncio.to_thread(
                        self._record_turn_usage,
                        agent_id=turn.agent_id,
                        user_id=turn.user_id,
                        thread_id=thread_id,
                        usage=turn.usage.usage,
                    )
        return turn.result

    # -- Raw harness-chunk stream (Dashboard WS, etc.) -------------------------
    # IM channels (DingTalk, Feishu, …) stream via __call__ → MessageEvent instead.

    async def iter_turn_chunks(self, msg: InboundMessage) -> AsyncIterator[dict[str, Any]]:
        """Run one agent turn and yield harness-native stream chunks.

        For transports that consume the dashboard chunk protocol (``token``,
        ``tool_result``, ``attachment``, ``done``, …) without going through
        ydsz-gateway :class:`MessageEvent` batching.

        IM channels use :meth:`__call__` → ``project_stream`` → ``MessageEvent``
        (e.g. DingTalk ``BaseChannel.handle_inbound``).
        """
        from ydsz.infra.metrics import METRICS  # noqa: PLC0415

        METRICS.inc("messages_total")
        METRICS.inc("channel_messages_total")

        agent_id = msg.tenant_id or ""
        if not agent_id:
            yield {"type": "error", "message": "No agent (tenant_id) specified"}
            yield {"type": "done"}
            return

        agent_row = self._agent_repo.get(agent_id)
        team_host = is_team_agent(agent_row)
        traj_on = self._agent_trajectory_enabled(agent_id, agent_row)
        user_id = resolve_user_id_for_message(
            msg,
            agent_owner_id=agent_row.user_id if agent_row is not None else None,
        )
        api_user_id = conversation_api_user_id(msg)
        session_key = session_key_from_message(msg, agent_id=agent_id)
        channel_type = msg.channel_type or "unknown"
        im_meta = session_metadata_from_message(msg)
        meta = msg.metadata or {}
        locale = resolve_user_locale(
            user_repo=self._user_repo,
            user_id=user_id,
            channel_type=channel_type,
            metadata=meta,
        )
        cmd = parse_slash(msg.text)
        if cmd is not None and cmd.name in HITL_APPROVAL_COMMANDS:
            usage_tracker = UsageTracker()
            slash_outcome = HitlSlashOutcome()
            async for ev in self._hitl.iter_slash_resolution(
                cmd,
                self._slash_ctx(
                    agent_id=agent_id,
                    user_id=user_id,
                    channel_type=channel_type,
                    session_key=session_key,
                    metadata=meta,
                ),
                agent_manager=self._agent_manager,
                locale=locale,
                usage_tracker=usage_tracker,
                outcome=slash_outcome,
                history_factory=self._begin_history,
                history_finalize=self._complete_resumed_history,
                member_hitl=self.teams.deliver_member_hitl,
            ):
                for frame in message_event_to_cli_chunks(ev):
                    yield _maybe_stamp_team_host(frame, agent_id, team_host)
            thread_id = self._thread_registry.get_bound_thread_id(session_key)
            if thread_id is None:
                thread_id = await self._thread_registry.get_or_create_by_key(
                    session_key=session_key,
                    agent_id=agent_id,
                    user_id=user_id,
                    channel_type=channel_type,
                    channel_channel_id=msg.channel_id or None,
                    channel_metadata=im_meta,
                )
            if slash_outcome.completed_turn and thread_id:
                self._touch_thread_after_turn(thread_id, msg.text)
                if usage_tracker.usage:
                    self._record_turn_usage(
                        agent_id=agent_id,
                        user_id=user_id,
                        thread_id=thread_id,
                        usage=usage_tracker.usage,
                    )
            yield _maybe_stamp_team_host(
                self._done_chunk(thread_id) if thread_id else {"type": "done"},
                agent_id,
                team_host,
            )
            return

        if cmd is None and bool(msg.text and msg.text.strip()):
            active_thread_id = _inbound_thread_id(msg) or self._thread_registry.get_bound_thread_id(
                session_key
            )
            ask_record = self._hitl.resolve_ask_pending(
                session_key,
                agent_id=agent_id,
                user_id=user_id,
                thread_id=active_thread_id,
            )
            if ask_record is not None:
                usage_tracker = UsageTracker()
                history_tracker = await self._begin_history(
                    agent_id, ask_record.thread_id, {}, resume=True
                )
                answer_outcome = HitlAnswerOutcome()
                try:
                    async for ev in self._hitl.iter_answer_resolution(
                        ask_record,
                        msg.text,
                        agent_manager=self._agent_manager,
                        locale=locale,
                        usage_tracker=usage_tracker,
                        history_tracker=history_tracker,
                        outcome=answer_outcome,
                        member_hitl=self.teams.deliver_member_hitl,
                    ):
                        for frame in message_event_to_cli_chunks(ev):
                            yield _maybe_stamp_team_host(frame, agent_id, team_host)
                finally:
                    from ydsz.infra.history.recorder import RecordingTracker  # noqa: PLC0415

                    if (
                        isinstance(history_tracker, RecordingTracker)
                        and answer_outcome.awaiting_more
                    ):
                        history_tracker.paused = True
                    await self._finish_history(
                        history_tracker, completed=answer_outcome.completed_turn
                    )
                if answer_outcome.completed_turn:
                    self._touch_thread_after_turn(ask_record.thread_id, msg.text)
                    if usage_tracker.usage:
                        self._record_turn_usage(
                            agent_id=agent_id,
                            user_id=user_id,
                            thread_id=ask_record.thread_id,
                            usage=usage_tracker.usage,
                        )
                    await self._record_turn_history(ask_record.thread_id, history_tracker)
                yield _maybe_stamp_team_host(
                    self._done_chunk(ask_record.thread_id),
                    agent_id,
                    team_host,
                )
                return

        handled, slash_lines, slash_actions = await try_handle_slash(
            msg.text,
            dispatcher=self._dispatcher,
            ctx=self._slash_ctx(
                agent_id=agent_id,
                user_id=user_id,
                channel_type=channel_type,
                session_key=session_key,
                metadata=meta,
            ),
        )
        if handled:
            thread_id = meta.get("thread_id")
            if not isinstance(thread_id, str) or not thread_id.strip():
                thread_id = await self._thread_registry.get_or_create_by_key(
                    session_key=session_key,
                    agent_id=agent_id,
                    user_id=user_id,
                    channel_type=channel_type,
                    channel_channel_id=msg.channel_id or None,
                    channel_metadata=im_meta,
                )
            await self._append_slash_checkpoint(
                agent_id=agent_id,
                thread_id=thread_id,
                command=msg.text,
                response_lines=slash_lines,
            )
            self._hitl.expire_pending_for_thread(thread_id, agent_id=agent_id, user_id=user_id)
            self.teams.cancel_member_hitl(thread_id)
            self._touch_thread_after_turn(thread_id, msg.text)
            for line in slash_lines:
                yield _maybe_stamp_team_host(
                    {"type": "token", "content": f"{line}\n"},
                    agent_id,
                    team_host,
                )
            for action in slash_actions:
                yield _maybe_stamp_team_host(
                    {"type": "slash_action", **action},
                    agent_id,
                    team_host,
                )
            yield _maybe_stamp_team_host({"type": "done"}, agent_id, team_host)
            return

        thread_id = meta.get("thread_id")
        if not isinstance(thread_id, str) or not thread_id.strip():
            thread_id = await self._thread_registry.get_or_create_by_key(
                session_key=session_key,
                agent_id=agent_id,
                user_id=user_id,
                channel_type=channel_type,
                channel_channel_id=msg.channel_id or None,
                channel_metadata=im_meta,
            )

        self._hitl.expire_pending_for_thread(thread_id, agent_id=agent_id, user_id=user_id)
        self.teams.cancel_member_hitl(thread_id)
        try:
            turn = await self._begin_chat(
                agent_id,
                thread_id,
                user_id,
                turn_id=str(meta.get("_turn_id") or ""),
                resume=str(meta.get("_resume_of") or ""),
            )
        except ValueError as exc:
            yield _maybe_stamp_team_host(
                {"type": "error", "message": str(exc)}, agent_id, team_host
            )
            yield _maybe_stamp_team_host({"type": "done"}, agent_id, team_host)
            return
        request = await self._build_dashboard_request(
            msg,
            agent_id=agent_id,
            user_id=user_id,
            session_key=session_key,
            thread_id=thread_id,
            meta=meta,
        )
        turn.recovery["manual_allowed"] = not team_host and bool(meta.get("_turn_id"))
        turn.recovery["options"] = {
            k: meta[k]
            for k in (
                "mcp_servers",
                "skills",
                "knowledge_base_ids",
                "conversation_mode",
                "session_mode",
            )
            if k in meta
        }
        if meta.get("_resume_of"):
            request["messages"] = []
        turn.bind(request)
        history_tracker = await self._begin_history(agent_id, thread_id, request)
        await self._observe_turn_start_context(
            agent_id=agent_id,
            thread_id=thread_id,
            request=request,
            meta=meta,
            phase="system",
            trajectory_enabled=traj_on,
        )
        self._observe_trajectory(
            agent_id=agent_id,
            thread_id=thread_id,
            chunk={"type": "user", "content": msg.text or "", "source": channel_type},
            enabled=traj_on,
        )
        await self._observe_turn_start_context(
            agent_id=agent_id,
            thread_id=thread_id,
            request=request,
            meta=meta,
            phase="context",
            trajectory_enabled=traj_on,
        )

        stream_ok = False
        failure_saved = False
        harness_workspace = harness_workspace_for_agent(self._agent_manager, agent_id)
        usage_tracker = turn.usage
        # Align with IM stream_project: only push after a live tool_call this
        # turn, then dedupe Overwrite replays and identical path/URL frames.
        saw_tool_call = False
        emitted_media_ids: set[str] = set()
        emitted_attachment_keys: set[str] = set()
        emitted_tool_error_ids: set[str] = set()

        try:
            async for chunk in iter_with_session_auto_approve(
                self._agent_manager.stream(agent_id, request),
                thread_id=thread_id,
                policies=self._hitl.session_policies,
                resume=lambda next_decisions: self._resume_with_api_identity(
                    agent_id, thread_id, next_decisions, api_user_id or user_id
                ),
            ):
                usage_tracker.observe(chunk)
                history_tracker.observe(chunk)
                from ydsz.infra.history.recorder import flush_tracker  # noqa: PLC0415

                await flush_tracker(history_tracker)
                self._observe_trajectory(
                    agent_id=agent_id,
                    thread_id=thread_id,
                    chunk=chunk,
                    enabled=traj_on,
                )
                if chunk.get("type") == "turn.retrying":
                    turn.progress(chunk)
                    await self._turn_progress(turn)
                if chunk.get("type") == "hitl_required":
                    request_payload = chunk.get("request")
                    if isinstance(request_payload, dict):
                        from ydsz.infra.gateway.hitl.coordinator import HitlStreamContext

                        request_payload = normalize_hitl_request(request_payload)
                        record = self._hitl.register_from_request(
                            request_payload,
                            ctx=HitlStreamContext(
                                thread_id=thread_id,
                                agent_id=agent_id,
                                user_id=user_id,
                                session_key=session_key,
                                channel_type=channel_type,
                            ),
                        )
                        request_payload["pending_id"] = record.pending_id
                        chunk = {
                            **chunk,
                            "request": request_payload,
                            "pending_id": record.pending_id,
                        }
                if chunk.get("type") == "tool_call_chunk":
                    saw_tool_call = True
                if chunk.get("type") == "tool_result":
                    log_failed_tool_results(
                        chunk,
                        agent_id=agent_id,
                        thread_id=thread_id,
                        seen=emitted_tool_error_ids,
                        live=saw_tool_call,
                    )
                    if harness_workspace is not None:
                        chunk = await enrich_tool_result_with_backend(
                            chunk,
                            agent_id=agent_id,
                            workspace=harness_workspace,
                        )
                        async for att in iter_dashboard_attachment_frames(
                            chunk,
                            agent_id=agent_id,
                            workspace=harness_workspace,
                            saw_tool_call=saw_tool_call,
                            emitted_media_ids=emitted_media_ids,
                            emitted_attachment_keys=emitted_attachment_keys,
                        ):
                            yield _maybe_stamp_team_host(att, agent_id, team_host)
                    else:
                        chunk = enrich_tool_result_for_dashboard(
                            chunk,
                            agent_id=agent_id,
                        )
                chunk = enrich_tool_stream_chunk(
                    chunk,
                    locale,
                    agent_manager=self._agent_manager,
                    agent_id=agent_id,
                    user_id=user_id,
                )
                yield _maybe_stamp_team_host(chunk, agent_id, team_host)
            stream_ok = True
        except Exception as exc:
            await self.finish_chat(thread_id, turn.id, exc)
            await self._record_stream_error(
                user_id=user_id, agent_id=agent_id, thread_id=thread_id, exc=exc
            )
            message, error_code = _stream_error(exc, locale)
            payload: dict[str, Any] = {"type": "error", "message": message}
            if error_code:
                payload["error_code"] = error_code
            history_tracker.observe(payload)
            await self._persist_incomplete_turn(thread_id, history_tracker, title_source=msg.text)
            failure_saved = True
            yield _maybe_stamp_team_host(payload, agent_id, team_host)
        finally:
            self._finish_trajectory(thread_id=thread_id, usage=usage_tracker.usage, enabled=traj_on)
            if not failure_saved and not stream_ok:
                await self._persist_incomplete_turn(
                    thread_id, history_tracker, title_source=msg.text
                )
            elif not failure_saved:
                await self._finish_history(history_tracker, completed=stream_ok)
        if stream_ok:
            self._touch_thread_after_turn(thread_id, msg.text)
            paused = (
                self._hitl.store.resolve_pending_for_thread(thread_id, agent_id=agent_id)
                is not None
            )
            await self.finish_chat(thread_id, turn.id, paused=paused)
            await self._record_turn_history(thread_id, history_tracker)
        yield _maybe_stamp_team_host(self._done_chunk(thread_id), agent_id, team_host)

    async def _resume_with_api_identity(
        self,
        agent_id: str,
        thread_id: str,
        decisions: list[dict[str, Any]],
        user_id: int,
    ) -> AsyncIterator[dict[str, Any]]:
        """Resume while the ``octop_api`` tool keeps the confirmed user identity."""
        from ydsz.infra.agents.octop_api import octop_api_turn_scope  # noqa: PLC0415

        with octop_api_turn_scope(user_id=user_id, agent_id=agent_id):
            async for chunk in self._agent_manager.resume_hitl(agent_id, thread_id, decisions):
                yield chunk

    async def iter_hitl_resume_chunks(
        self,
        *,
        agent_id: str,
        thread_id: str,
        user_id: int,
        decisions: list[dict[str, Any]],
    ) -> AsyncIterator[dict[str, Any]]:
        """Resume a dashboard HITL turn with the normal history bookkeeping."""
        usage_tracker = UsageTracker()
        history_tracker = await self._begin_history(agent_id, thread_id, {}, resume=True)
        completed = False
        failure_saved = False
        traj_on = self._agent_trajectory_enabled(agent_id)
        team_host = is_team_agent(self._agent_manager.get_row(agent_id))
        saw_tool_call = False
        emitted_tool_error_ids: set[str] = set()
        try:
            async for chunk in iter_with_session_auto_approve(
                self._resume_with_api_identity(
                    agent_id,
                    thread_id,
                    decisions,
                    user_id,
                ),
                thread_id=thread_id,
                policies=self._hitl.session_policies,
                resume=lambda next_decisions: self._resume_with_api_identity(
                    agent_id, thread_id, next_decisions, user_id
                ),
            ):
                usage_tracker.observe(chunk)
                history_tracker.observe(chunk)
                from ydsz.infra.history.recorder import flush_tracker  # noqa: PLC0415

                await flush_tracker(history_tracker)
                self._observe_trajectory(
                    agent_id=agent_id,
                    thread_id=thread_id,
                    chunk=chunk,
                    enabled=traj_on,
                )
                if chunk.get("type") == "tool_call_chunk":
                    saw_tool_call = True
                if chunk.get("type") == "tool_result":
                    log_failed_tool_results(
                        chunk,
                        agent_id=agent_id,
                        thread_id=thread_id,
                        seen=emitted_tool_error_ids,
                        live=saw_tool_call,
                    )
                yield _maybe_stamp_team_host(chunk, agent_id, team_host)
            completed = True
        except Exception as exc:
            await self._record_stream_error(
                user_id=user_id, agent_id=agent_id, thread_id=thread_id, exc=exc
            )
            locale = resolve_user_locale(
                user_repo=self._user_repo,
                user_id=user_id,
                channel_type="dashboard",
            )
            message, error_code = _stream_error(exc, locale)
            payload: dict[str, Any] = {"type": "error", "message": message}
            if error_code:
                payload["error_code"] = error_code
            history_tracker.observe(payload)
            await self._persist_incomplete_turn(thread_id, history_tracker, title_source=None)
            failure_saved = True
            yield _maybe_stamp_team_host(payload, agent_id, team_host)
        finally:
            self._finish_trajectory(thread_id=thread_id, usage=usage_tracker.usage, enabled=traj_on)
            if not failure_saved and not completed:
                await self._persist_incomplete_turn(thread_id, history_tracker, title_source=None)
            elif not failure_saved:
                await self._finish_history(history_tracker, completed=completed)
            if completed:
                self._touch_thread_after_turn(thread_id, None)
                self._record_turn_usage(
                    agent_id=agent_id,
                    user_id=user_id,
                    thread_id=thread_id,
                    usage=usage_tracker.usage,
                )
                await self._record_turn_history(thread_id, history_tracker)

    async def _build_dashboard_request(
        self,
        msg: InboundMessage,
        *,
        agent_id: str,
        user_id: int,
        session_key: str,
        thread_id: str,
        meta: dict[str, Any],
    ) -> dict[str, Any]:
        from ydsz.infra.gateway.process.message_keys import COMPOSER_CTX_KEY  # noqa: PLC0415

        media_backend = media_backend_for_agent(self._agent_manager, agent_id)
        source = f"{msg.channel_type}/{msg.channel_id}"
        locale = resolve_user_locale(
            user_repo=self._user_repo,
            user_id=user_id,
            channel_type=msg.channel_type or "unknown",
            metadata=meta,
        )
        content = await build_content_from_message(
            msg,
            media_backend=media_backend,
            locale=locale,
        )
        model_route = self._resolve_harness_model_route(
            agent_id,
            thread_id,
            meta,
            user_id=user_id,
            needs_multimodal=content_blocks_need_vision(content),
        )
        model_ref = model_route.model_ref
        reasoning_overrides = self._resolve_reasoning_overrides(
            user_id=user_id,
            thread_id=thread_id,
            model_ref=model_ref,
            meta=meta,
        )

        message_kwargs: dict[str, Any] = {}
        composer = meta.get(COMPOSER_CTX_KEY)
        if isinstance(composer, dict) and composer:
            message_kwargs[COMPOSER_CTX_KEY] = composer
        attachments = meta.get(INBOUND_ATTACHMENTS_KEY)
        if not isinstance(attachments, list) or not attachments:
            attachments = inbound_attachments_from_parts(msg.content)
        if attachments:
            message_kwargs[INBOUND_ATTACHMENTS_KEY] = attachments

        explicit_mcp = meta.get("mcp_servers")
        # Dashboard always sends mcp_servers (possibly []); trust that list so
        # users can opt out of default_open for a turn. Missing key → IM-style defaults.
        if isinstance(explicit_mcp, list):
            apply_defaults = False
        else:
            explicit_mcp = None
            apply_defaults = True
        mcp_servers = await self._resolve_turn_mcp_servers(
            agent_id=agent_id,
            user_id=user_id,
            explicit=explicit_mcp,
            apply_defaults=apply_defaults,
        )
        if mcp_servers:
            # Keep history chips aligned with the servers actually injected.
            if isinstance(composer, dict) and composer:
                stamped = dict(composer)
                stamped["connectors"] = list(mcp_servers)
                message_kwargs[COMPOSER_CTX_KEY] = stamped
            else:
                from ydsz.infra.gateway.process.message_keys import (  # noqa: PLC0415
                    build_composer_context,
                )

                row = self._agent_repo.get(agent_id)
                default_model = (row.default_model if row is not None else None) or None
                built = build_composer_context(
                    mcp_servers=mcp_servers,
                    skills=meta.get("skills") if isinstance(meta.get("skills"), list) else None,
                    target_agent_ids=None,
                    model_ref=model_ref,
                    default_model=default_model,
                )
                if built:
                    message_kwargs[COMPOSER_CTX_KEY] = built

        request = build_harness_request(
            thread_id=thread_id,
            user_id=user_id,
            agent_id=agent_id,
            session_key=session_key,
            source=source,
            content=content,
            model=model_ref,
            auto_route=model_route.automatic,
            message_kwargs=message_kwargs or None,
            reasoning_overrides=reasoning_overrides,
            api_user_id=conversation_api_user_id(msg),
        )
        self.teams.stamp_host_runtime(request, agent_id)
        self._attach_turn_knowledge_config(
            request,
            user_id=user_id,
            is_admin=bool(meta.get("user_is_admin")),
            explicit_ids=meta.get("knowledge_base_ids")
            if isinstance(meta.get("knowledge_base_ids"), list)
            else None,
            locale=locale,
            agent_id=agent_id,
        )

        if mcp_servers:
            request["mcp_servers"] = mcp_servers
        if "skills" in meta:
            request["skills"] = meta["skills"]
        self._apply_turn_hitl_policy(thread_id, meta)
        return self._stamp_turn_conversation_mode(
            request,
            agent_id=agent_id,
            thread_id=thread_id,
            meta=meta,
            user_text=msg.text,
            mcp_servers=mcp_servers,
            locale=locale,
        )

    def _apply_turn_hitl_policy(self, thread_id: str, meta: dict[str, Any] | None) -> None:
        raw = (meta or {}).get("hitl_policy")
        if raw is None:
            return
        self._hitl.session_policies.set(thread_id, raw)

    def _is_managed_agent(self, agent_id: str) -> bool:
        getter = getattr(self._agent_manager, "get_row", None)
        if not callable(getter):
            return False
        try:
            row = getter(agent_id)
        except Exception:
            return False
        from ydsz.infra.agents.managed import is_managed_agent

        return is_managed_agent(row)

    def _stamp_managed_session_mode(
        self,
        request: dict[str, Any],
        *,
        agent_id: str,
        thread_id: str,
        meta: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """Keep the underlying agent's mode id. Do not apply Ask / Plan / Craft."""
        from ydsz.infra.agents.acp.session_modes import resolve_managed_session_mode

        explicit = (meta or {}).get("session_mode")
        thread = self._thread_registry.get_thread(thread_id)
        stored = thread.conversation_mode if thread is not None else None
        config: dict[str, Any] = {}
        getter = getattr(self._agent_manager, "get_config", None)
        if callable(getter):
            try:
                loaded = getter(agent_id)
            except Exception:
                loaded = None
            if isinstance(loaded, dict):
                config = loaded
        pinned = resolve_managed_session_mode(explicit=explicit, stored=None, config={})
        if pinned:
            self._thread_registry.update_composer(thread_id, conversation_mode=pinned)
            stored = pinned
        mode = resolve_managed_session_mode(explicit=explicit, stored=stored, config=config)
        if mode:
            configurable = request.get("configurable")
            if not isinstance(configurable, dict):
                configurable = {}
                request["configurable"] = configurable
            configurable["acp_session_mode"] = mode
        return request

    def _sync_and_resolve_conversation_mode(
        self,
        agent_id: str,
        thread_id: str,
        *,
        meta: dict[str, Any] | None,
        user_text: str,
    ) -> tuple[Any, str | None]:
        from ydsz.infra.agents.conversation_mode import (
            is_plan_execute_utterance,
            parse_conversation_mode,
            resolve_conversation_mode,
        )

        thread = self._thread_registry.get_thread(thread_id)
        thread_mode = thread.conversation_mode if thread is not None else None
        pending = (thread.pending_plan_path if thread is not None else None) or ""
        explicit = (meta or {}).get("conversation_mode")
        sticky = parse_conversation_mode(thread_mode)
        if pending and sticky == "plan" and is_plan_execute_utterance(user_text):
            self._thread_registry.update_composer(
                thread_id,
                conversation_mode="craft",
                pending_plan_path=None,
            )
            return "craft", pending
        mode = resolve_conversation_mode(
            explicit=explicit,
            thread_mode=thread_mode,
            default_mode=self._agent_manager.get_config(agent_id).get("conversation_mode"),
        )
        if isinstance(explicit, str) and explicit in ("ask", "plan", "craft"):
            self._thread_registry.update_composer(
                thread_id,
                conversation_mode=explicit,
            )
        return mode, None

    def _stamp_turn_conversation_mode(
        self,
        request: dict[str, Any],
        *,
        agent_id: str,
        thread_id: str,
        meta: dict[str, Any] | None,
        user_text: str,
        mcp_servers: list[str] | None,
        locale: str,
    ) -> dict[str, Any]:
        from ydsz.infra.agents.conversation_mode import execute_user_message

        if self._is_managed_agent(agent_id):
            return self._stamp_managed_session_mode(
                request, agent_id=agent_id, thread_id=thread_id, meta=meta
            )
        mode, execute_path = self._sync_and_resolve_conversation_mode(
            agent_id, thread_id, meta=meta, user_text=user_text
        )
        if execute_path:
            _overwrite_last_user_text(request, execute_user_message(execute_path, locale))
        self._attach_conversation_mode(request, mode)
        if mode in ("ask", "plan"):
            request.pop("mcp_servers", None)
            request["skills"] = []
        elif mcp_servers:
            request["mcp_servers"] = mcp_servers
        return request

    def _attach_conversation_mode(self, request: dict[str, Any], mode: Any) -> None:
        from ydsz.infra.agents.conversation_mode import stamp_conversation_mode

        stamp_conversation_mode(request, mode)

    def _enforce_group_tool_policy(
        self,
        request: dict[str, Any],
        *,
        agent_row: Any,
        msg: Any,
    ) -> dict[str, Any]:
        """Force a conservative tool mode for non-owner IM group senders (#2396).

        Group members share the owner's identity, so the enforced
        ``conversation_mode`` (harness middleware) — not prompt text — is what
        keeps them from driving workspace tools. Configured per agent via
        ``config_json``: ``im_group_tool_policy`` = inherit | read_only | none,
        with ``im_group_owner_sender_ids`` exempting trusted senders.
        """
        from ydsz.infra.gateway.process.im_group_policy import (
            enforced_group_conversation_mode,
            parse_config_json_safe,
        )

        cfg = parse_config_json_safe(getattr(agent_row, "config_json", None))
        mode = enforced_group_conversation_mode(
            cfg,
            is_group_chat=chat_type_from_message(msg) == "group",
            sender_id=(msg.metadata or {}).get("sender_id"),
        )
        if mode is None:
            return request
        self._attach_conversation_mode(request, mode)
        request.pop("mcp_servers", None)
        request["skills"] = []
        return request

    def _done_chunk(self, thread_id: str) -> dict[str, Any]:
        payload: dict[str, Any] = {"type": "done"}
        thread = self._thread_registry.get_thread(thread_id)
        if thread is None:
            return payload
        if thread.conversation_mode:
            payload["conversation_mode"] = thread.conversation_mode
        if thread.pending_plan_path:
            payload["pending_plan_path"] = thread.pending_plan_path
        return payload

    def _plan_ready_hint(self, thread_id: str, locale: str) -> str:
        from ydsz.i18n import tr
        from ydsz.infra.agents.conversation_mode import parse_conversation_mode

        thread = self._thread_registry.get_thread(thread_id)
        if thread is None:
            return ""
        if parse_conversation_mode(thread.conversation_mode) != "plan":
            return ""
        path = (thread.pending_plan_path or "").strip()
        if not path:
            return ""
        return tr("conversation_mode.plan_ready", locale, path=path)

    def _attach_turn_knowledge_config(
        self,
        request: dict[str, Any],
        *,
        user_id: int,
        is_admin: bool,
        explicit_ids: list[str] | None,
        locale: str,
        agent_id: str | None = None,
    ) -> None:
        """Expose selected knowledge-base ids for the search_knowledge tool."""
        if self._knowledge_services is None:
            return
        bases = (
            self._knowledge_services.knowledge_repo.list_all()
            if is_admin
            else self._knowledge_services.knowledge_repo.list_visible(user_id)
        )
        extra_ids = self._agent_manager.default_knowledge_base_ids(agent_id) if agent_id else None
        stamp_turn_knowledge_config(
            request,
            visible_bases=bases,
            explicit_ids=explicit_ids,
            owner_user_id=user_id,
            extra_ids=extra_ids,
            is_admin=is_admin,
            locale=locale,
        )

    async def _resolve_turn_mcp_servers(
        self,
        *,
        agent_id: str,
        user_id: int,
        explicit: list[str] | None,
        apply_defaults: bool | None = None,
        raise_on_failure: bool = True,
    ) -> list[str] | None:
        """Merge turn picks with default_open and ensure tools are loaded.

        Dashboard / HTTP paths should keep ``raise_on_failure=True`` so the
        client sees a clear MCP load error. IM ingress uses ``False`` so a
        flaky connector does not abort the whole message turn.
        """
        from ydsz.infra.agents.teams import is_team_agent  # noqa: PLC0415
        from ydsz.infra.errors import ErrorCode, YdszError  # noqa: PLC0415

        # Team hosts only dispatch — never attach MCP tools.
        if is_team_agent(self._agent_manager.get_row(agent_id)):
            return None

        extra_defaults = self._agent_manager.default_mcp_servers(agent_id)
        merged = self._agent_manager.merge_turn_mcp_servers(
            user_id,
            explicit,
            apply_defaults=apply_defaults,
            extra_defaults=extra_defaults,
        )
        if not merged:
            return None
        failed = await self._agent_manager.prepare_chat_mcp(
            agent_id,
            merged,
            connector_user_id=user_id,
        )
        if failed:
            detail = f"mcp load failed: {', '.join(failed)}"
            if raise_on_failure:
                raise YdszError(ErrorCode.CONNECTOR_MCP_LOAD_FAILED, detail)
            logger.warning(
                "skipping turn MCP for agent=%s user=%s (%s)",
                agent_id,
                user_id,
                detail,
            )
            return None
        return merged

    async def _record_stream_error(
        self,
        *,
        user_id: int,
        agent_id: str,
        exc: Exception,
        thread_id: str = "",
    ) -> None:
        from ydsz.infra.metrics import METRICS as _M  # noqa: PLC0415

        _M.inc("stream_errors_total")
        log_turn_failure(
            "stream",
            detail=str(exc),
            agent_id=agent_id,
            thread_id=thread_id,
            exc=exc,
            level=logging.ERROR,
        )
        user_row = self._user_repo.get(user_id)
        actor = user_row.username if user_row else str(user_id)
        self._audit_repo.write(
            actor=actor,
            action="agent.stream.error",
            target=agent_id,
            payload=str(exc),
        )

    def _touch_thread_after_turn(self, thread_id: str, title_source: str | None) -> None:
        self._thread_registry.touch_last_active(thread_id)
        if title_source:
            self._thread_registry.set_title_if_null(thread_id, title_source)

    def _record_turn_usage(
        self,
        *,
        agent_id: str,
        user_id: int,
        thread_id: str,
        usage: dict[str, Any] | None,
        outcome: dict[str, Any] | None = None,
        expected_turn: str | None = None,
    ) -> None:
        if self._usage_repo is None or (not usage and outcome is None):
            return
        record_turn_usage(
            self._usage_repo,
            agent_id=agent_id,
            user_id=user_id,
            thread_id=thread_id,
            usage=usage or {},
            outcome=outcome,
            expected_turn=expected_turn,
        )

    async def _persist_incomplete_turn(
        self,
        thread_id: str,
        tracker: TurnHistoryTracker,
        *,
        title_source: str | None,
    ) -> None:
        """Keep partial tokens (and any error) when a turn is stopped or fails."""
        self._touch_thread_after_turn(thread_id, title_source)
        await self._record_turn_history(thread_id, tracker, completed=False)

    async def _record_turn_history(
        self,
        thread_id: str,
        tracker: TurnHistoryTracker,
        *,
        completed: bool = True,
    ) -> None:
        await self._record_file_checkpoints(thread_id, tracker)
        from ydsz.infra.history.recorder import RecordingTracker  # noqa: PLC0415

        if isinstance(tracker, RecordingTracker):
            if tracker.turn["format"] == "legacy":
                await asyncio.to_thread(
                    tracker.archive.messages.append_legacy_interval, thread_id, tracker.inputs
                )
                await tracker.finish(completed=completed)
            elif not completed:
                await tracker.finish(completed=False)
            return
        if self._thread_message_repo is None:
            return
        try:
            self._thread_message_repo.append_if_ready(thread_id, tracker.inputs)
        except Exception:
            # History projection is a read optimization and must never turn a
            # successful model response into a failed chat turn.
            logger.warning(
                "failed to append thread history projection for thread=%s",
                thread_id,
                exc_info=True,
            )

    async def _record_file_checkpoints(self, thread_id: str, tracker: TurnHistoryTracker) -> None:
        """Drain harness write checkpoints and persist them for this turn.

        Best-effort: checkpoint capture must never fail a successful turn.
        """
        try:
            row = self._thread_registry.get_thread(thread_id)
            agent_id = getattr(row, "agent_id", None) if row is not None else None
            if not agent_id:
                return
            agent = self._agent_manager.get_agent(agent_id)
            pop = getattr(agent, "pop_file_changes", None)
            if pop is None:
                return
            changes = call_capture_api(pop, thread_id)
            if not changes:
                return
            # The key is the last assistant-role projection row id.
            message_id = None
            for m in reversed(tracker.inputs):
                role = getattr(m, "role", None)
                if role in ("human", "user"):
                    break
                if role in ("ai", "assistant") and getattr(m, "message_id", None):
                    message_id = m.message_id
                    break
            if not message_id:
                return
            from ydsz.infra.agents.file_checkpoints import save_checkpoints  # noqa: PLC0415

            workspace = self._agent_manager.resolve_workspace_dir(agent_id)
            await asyncio.to_thread(save_checkpoints, workspace, thread_id, message_id, changes)
        except Exception:
            logger.warning(
                "failed to persist file checkpoints for thread=%s",
                thread_id,
                exc_info=True,
            )

    async def _append_slash_checkpoint(
        self,
        *,
        agent_id: str,
        thread_id: str,
        command: str,
        response_lines: list[str],
    ) -> None:
        """Save slash history, honoring the command's checkpoint persistence policy."""
        turn_id = new_ulid()
        response = "\n".join(response_lines).strip()
        canonical: list[HumanMessage | AIMessage] = [
            HumanMessage(content=command, id=f"slash:{turn_id}:human"),
        ]
        if response:
            canonical.append(AIMessage(content=response, id=f"slash:{turn_id}:assistant"))
        parsed = parse_slash(command)
        spec = spec_for(parsed.name) if parsed is not None else None
        if spec is not None and not spec.persist_checkpoint:
            appended: list[BaseMessage] = list(canonical)
        else:
            try:
                harness = self._agent_manager.get_agent(agent_id)
                appended = await harness.aappend_messages(thread_id, canonical)
            except Exception:
                logger.warning(
                    "failed to append slash checkpoint for thread=%s",
                    thread_id,
                    exc_info=True,
                )
                return
        if self._thread_message_repo is None:
            return
        try:
            self._thread_message_repo.append_if_ready(
                thread_id,
                message_inputs(appended, dedupe_missing_ids=True),
            )
        except Exception:
            logger.warning(
                "failed to append slash history projection for thread=%s",
                thread_id,
                exc_info=True,
            )


def _mcp_server_names(raw: Any) -> list[str] | None:
    if isinstance(raw, list):
        names = [str(item).strip() for item in raw if str(item).strip()]
        return names or None
    if isinstance(raw, dict):
        names = [str(key).strip() for key in raw if str(key).strip()]
        return names or None
    return None

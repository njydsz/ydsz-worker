"""Observability configuration API (admin)."""

from __future__ import annotations

from typing import Any, cast

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from ydsz.api.deps import get_server, require_permission
from ydsz.infra.agents.settings.cls_observability import ClsObservabilitySettings
from ydsz.infra.utils.locale import resolve_request_locale

router = APIRouter()


class LangfuseConfigResponse(BaseModel):
    enabled: bool
    public_key: str
    host: str
    secret_key_set: bool
    configured: bool


class LangfuseConfigBody(BaseModel):
    enabled: bool = False
    public_key: str = ""
    host: str = Field(
        default="", description="Langfuse server URL, e.g. https://cloud.langfuse.com"
    )
    secret_key: str | None = Field(
        default=None,
        description="Omit to keep the existing secret key unchanged.",
    )


class LangfuseTestBody(BaseModel):
    public_key: str | None = None
    host: str | None = None
    secret_key: str | None = None


def _to_response(cfg: Any) -> LangfuseConfigResponse:
    return LangfuseConfigResponse(
        enabled=cfg.enabled,
        public_key=cfg.public_key,
        host=cfg.host,
        secret_key_set=cfg.secret_key_set,
        configured=cfg.configured,
    )


@router.get("/langfuse", summary="Get Langfuse observability config")
async def get_langfuse_config(
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> LangfuseConfigResponse:
    return _to_response(server.app_runtime.agent_registry.langfuse.load())


@router.put("/langfuse", summary="Update Langfuse observability config")
async def put_langfuse_config(
    body: LangfuseConfigBody,
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> LangfuseConfigResponse:
    cfg = server.app_runtime.agent_registry.save_langfuse(
        enabled=body.enabled,
        public_key=body.public_key,
        host=body.host,
        secret_key=body.secret_key,
    )
    return _to_response(cfg)


@router.post("/langfuse/test", summary="Test Langfuse connection")
async def test_langfuse_connection(
    body: LangfuseTestBody,
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> dict[str, Any]:
    return cast(
        dict[str, Any],
        await server.app_runtime.agent_registry.langfuse.test_connection(
            public_key=body.public_key,
            host=body.host,
            secret_key=body.secret_key,
        ),
    )


# ---------------------------------------------------------------------------
# Dashboard metrics — full Metrics snapshot + agent health
# ---------------------------------------------------------------------------


class AgentMetricsResponse(BaseModel):
    """Aggregate counters for the dashboard system-health panel.

    Only counters with a real collection point are exposed; a metric that is
    always zero is worse than no metric because it reads as "nothing happened".
    """

    agent_active: int
    agent_boots_total: int
    agent_boot_errors_total: int
    agent_reloads_total: int
    agent_start_avg_ms: float
    llm_calls_total: int
    llm_tokens_in_total: int
    llm_tokens_out_total: int
    stream_errors_total: int
    tool_calls_total: int
    cron_runs_total: int
    cron_errors_total: int
    channel_messages_total: int
    knowledge_docs_indexed_total: int
    knowledge_index_errors_total: int


class AgentHealthEntry(BaseModel):
    """Per-agent live state (for per-agent health inspection)."""

    agent_id: str
    active: bool
    display_name: str
    owner: str | None
    model: str | None


class FullMetricsResponse(BaseModel):
    counters: AgentMetricsResponse
    agents: list[AgentHealthEntry]


@router.get("/metrics/agents", summary="Dashboard metrics: counters + agent health")
async def get_agent_metrics(
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> FullMetricsResponse:
    """Return aggregate counters and per-agent live state for the admin dashboard."""
    from ydsz.infra.metrics import METRICS

    snap = METRICS.snapshot()
    registry = server.app_runtime.agent_registry
    agent_rows = list(registry.list_rows())
    active_agents = sum(1 for row in agent_rows if registry.is_agent_active(row.agent_id))
    counters = AgentMetricsResponse(
        agent_active=active_agents,
        agent_boots_total=snap["agent_boots_total"],
        agent_boot_errors_total=snap["agent_boot_errors_total"],
        agent_reloads_total=snap["agent_reloads_total"],
        agent_start_avg_ms=METRICS.avg_ms("agent_start_ms"),
        llm_calls_total=snap["llm_calls_total"],
        llm_tokens_in_total=snap["llm_tokens_in_total"],
        llm_tokens_out_total=snap["llm_tokens_out_total"],
        stream_errors_total=snap["stream_errors_total"],
        tool_calls_total=snap["tool_calls_total"],
        cron_runs_total=snap["cron_runs_total"],
        cron_errors_total=snap["cron_errors_total"],
        channel_messages_total=snap["channel_messages_total"],
        knowledge_docs_indexed_total=snap["knowledge_docs_indexed_total"],
        knowledge_index_errors_total=snap["knowledge_index_errors_total"],
    )
    agents: list[AgentHealthEntry] = []
    for row in agent_rows:
        agents.append(
            AgentHealthEntry(
                agent_id=row.agent_id,
                active=registry.is_agent_active(row.agent_id),
                display_name=row.name or row.agent_id,
                owner=registry._owner_username(row)
                if hasattr(registry, "_owner_username")
                else None,
                model=row.default_model or None,
            )
        )
    return FullMetricsResponse(counters=counters, agents=agents)


@router.get("/metrics/prometheus", summary="Prometheus-compatible metrics scraping endpoint")
async def get_prometheus_metrics(
    server: Any = Depends(get_server),
) -> Any:
    """Expose counters in Prometheus ``text/plain`` exposition format.

    No auth — inside-firewall only. Point Prometheus at ``/api/observability/metrics/prometheus``.
    Content-Type follows the Prometheus exposition spec.
    """
    from fastapi.responses import PlainTextResponse

    from ydsz.infra.metrics import METRICS

    snap = METRICS.snapshot()
    lines: list[str] = []
    for key, value in snap.items():
        doc = _PROMETHEUS_DOCS.get(key, "")
        if doc:
            lines.append(f"# HELP {key} {doc}")
        lines.append(f"# TYPE {key} counter")
        lines.append(f"{key} {value}")
        lines.append("")
    return PlainTextResponse(
        content="\n".join(lines),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )


_PROMETHEUS_DOCS: dict[str, str] = {
    "agent_boots_total": "Total agent boot attempts",
    "agent_boot_errors_total": "Agent boot failures",
    "agent_reloads_total": "Hot-reload invocations",
    "messages_total": "Messages processed",
    "llm_calls_total": "LLM invoke calls",
    "llm_tokens_in_total": "Input tokens consumed",
    "llm_tokens_out_total": "Output tokens consumed",
    "stream_errors_total": "Streaming errors",
    "tool_calls_total": "Tool invocations",
    "cron_runs_total": "Cron job executions",
    "cron_errors_total": "Cron job errors",
    "channel_messages_total": "Messages arriving from IM channels",
    "knowledge_docs_indexed_total": "Knowledge documents indexed",
    "knowledge_index_errors_total": "Knowledge indexing failures",
}


class ClsTopicItem(BaseModel):
    topic_id: str
    flag: str = ""


class ClsApplicationItem(BaseModel):
    application_id: str
    application_name: str
    access_type: str
    region: str
    topic_id: str
    logset_id: str = ""
    log_topics: list[ClsTopicItem] = Field(default_factory=list)
    created: bool = False


class ClsConfigResponse(BaseModel):
    enabled: bool
    auth_mode: str = "aksk"
    region: str
    topic_id: str
    application_id: str
    application_name: str
    access_type: str
    use_internal_endpoint: bool
    mask_content: bool
    secret_id_masked: str
    secret_id_set: bool
    secret_key_set: bool
    api_key_masked: str = ""
    api_key_set: bool = False
    configured: bool
    endpoint: str
    active_backend: str = "none"
    application_created: bool = False


class ClsConfigBody(BaseModel):
    enabled: bool = False
    auth_mode: str | None = Field(
        default=None,
        description="CLS authentication mode: 'aksk' (SecretId/SecretKey) or 'api_key' (x-cls-apikey).",
    )
    region: str = Field(
        default="",
        description="Tencent Cloud region, e.g. ap-guangzhou (optional when endpoint is set)",
    )
    endpoint: str | None = Field(
        default=None,
        description="Optional CLS endpoint host or OTLP URL (e.g. ap-guangzhou.cls.tencentcs.com or https://.../v1/traces).",
    )
    topic_id: str = Field(
        default="",
        description="Existing CLS Trace TopicId. Leave empty with auto_create_app=true to create automatically.",
    )
    application_id: str = ""
    application_name: str = Field(
        default="ydsz",
        description="CLS AgentObs application name (also used as OpenTelemetry service.name).",
    )
    access_type: str = Field(
        default="Langfuse",
        description="CLS AgentObs access type: Langfuse or Agent.",
    )
    use_internal_endpoint: bool = False
    mask_content: bool = False
    api_key: str | None = Field(
        default=None,
        description="Tencent Cloud CLS API Key (cls_ik_...). Omit to keep the existing API Key unchanged.",
    )
    secret_id: str | None = Field(
        default=None,
        description="Tencent Cloud SecretId. Omit to keep the existing SecretId unchanged.",
    )
    secret_key: str | None = Field(
        default=None,
        description="Tencent Cloud SecretKey. Omit to keep the existing SecretKey unchanged.",
    )
    auto_create_app: bool = Field(
        default=False,
        description="When enabled=true and topic_id is empty, auto-create (or reuse) a CLS application.",
    )
    logset_id: str | None = Field(
        default=None,
        description="Optional existing CLS LogsetId when creating an application.",
    )
    reuse_existing: bool = Field(
        default=True,
        description="When auto-creating an application, reuse an existing one with the same name and access_type.",
    )


class ClsListApplicationsBody(BaseModel):
    region: str | None = None
    access_type: str | None = None
    application_name: str | None = None
    secret_id: str | None = None
    secret_key: str | None = None


class ClsApplicationListResponse(BaseModel):
    applications: list[ClsApplicationItem]


class ClsCreateApplicationBody(BaseModel):
    region: str | None = None
    application_name: str = "ydsz"
    access_type: str = "Langfuse"
    logset_id: str | None = None
    reuse_existing: bool = True
    secret_id: str | None = None
    secret_key: str | None = None


class ClsCreateApiKeyBody(BaseModel):
    region: str | None = None
    application_id: str | None = None
    api_key_name: str = ""
    secret_id: str | None = None
    secret_key: str | None = None


class ClsApiKeyResponse(BaseModel):
    api_key: str
    api_key_masked: str
    application_id: str
    region: str
    api_key_name: str = ""


class ClsTestBody(BaseModel):
    region: str | None = None
    endpoint: str | None = None
    topic_id: str | None = None
    use_internal_endpoint: bool | None = None
    auth_mode: str | None = None
    api_key: str | None = None
    secret_id: str | None = None
    secret_key: str | None = None


class ClsProbeResponse(BaseModel):
    ok: bool
    api_ok: bool | None = Field(
        default=None, description="Whether the management API probe succeeded."
    )
    otlp_ok: bool | None = Field(
        default=None, description="Whether the Trace Topic accepted an OTLP probe."
    )
    endpoint: str | None = None
    error: str | None = None


def _to_cls_response(
    cfg: ClsObservabilitySettings,
    *,
    active_backend: str,
    application_created: bool = False,
) -> ClsConfigResponse:
    return ClsConfigResponse(
        **cfg.to_dict(),
        active_backend=active_backend,
        application_created=application_created,
    )


def _to_cls_app_item(app: Any) -> ClsApplicationItem:
    return ClsApplicationItem(
        application_id=app.application_id,
        application_name=app.application_name,
        access_type=app.access_type,
        region=app.region,
        topic_id=app.topic_id,
        logset_id=app.logset_id,
        log_topics=[
            ClsTopicItem(topic_id=t["topic_id"], flag=t.get("flag", "")) for t in app.log_topics
        ],
        created=bool(app.created),
    )


@router.get("/langfuse", summary="Get Langfuse observability config")
async def get_langfuse_config(
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> LangfuseConfigResponse:
    return _to_response(server.app_runtime.agent_registry.langfuse.load())


@router.put("/langfuse", summary="Update Langfuse observability config")
async def put_langfuse_config(
    body: LangfuseConfigBody,
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> LangfuseConfigResponse:
    cfg = server.app_runtime.agent_registry.save_langfuse(
        enabled=body.enabled,
        public_key=body.public_key,
        host=body.host,
        secret_key=body.secret_key,
    )
    return _to_response(cfg)


@router.post("/langfuse/test", summary="Test Langfuse connection")
async def test_langfuse_connection(
    body: LangfuseTestBody,
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> dict[str, Any]:
    return cast(
        dict[str, Any],
        await server.app_runtime.agent_registry.langfuse.test_connection(
            public_key=body.public_key,
            host=body.host,
            secret_key=body.secret_key,
        ),
    )


@router.get("/cls", summary="Get Tencent Cloud CLS observability config")
async def get_cls_config(
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> ClsConfigResponse:
    registry = server.app_runtime.agent_registry
    return _to_cls_response(
        registry.cls_observability.load(),
        active_backend=registry.active_observability_backend(),
    )


@router.put("/cls", summary="Update Tencent Cloud CLS observability config")
async def put_cls_config(
    body: ClsConfigBody,
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> ClsConfigResponse:
    registry = server.app_runtime.agent_registry
    cfg, provisioned = await registry.save_cls(
        enabled=body.enabled,
        auth_mode=body.auth_mode,
        region=body.region,
        endpoint=body.endpoint,
        topic_id=body.topic_id,
        application_id=body.application_id,
        application_name=body.application_name,
        access_type=body.access_type,
        use_internal_endpoint=body.use_internal_endpoint,
        mask_content=body.mask_content,
        api_key=body.api_key,
        secret_id=body.secret_id,
        secret_key=body.secret_key,
        auto_create_app=body.auto_create_app,
        logset_id=body.logset_id,
        reuse_existing=body.reuse_existing,
    )
    return _to_cls_response(
        cfg,
        active_backend=registry.active_observability_backend(),
        application_created=bool(provisioned and provisioned.created),
    )


@router.get(
    "/cls/effective", summary="Show CLS settings including the deployment environment fallback"
)
async def get_effective_cls_config(
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> ClsConfigResponse:
    backend, cfg = server.app_runtime.agent_registry.effective_cls_settings()
    return _to_cls_response(cfg, active_backend=backend)


@router.post(
    "/cls/effective/test",
    summary="Probe the configured CLS trace endpoint",
    response_model_exclude_unset=True,
)
async def test_effective_cls_config(
    request: Request,
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> ClsProbeResponse:
    registry = server.app_runtime.agent_registry
    result = await registry.test_effective_cls_connection(resolve_request_locale(request))
    return ClsProbeResponse.model_validate(result)


@router.post(
    "/cls/applications/list", summary="List existing Tencent Cloud CLS AgentObs applications"
)
async def list_cls_applications(
    body: ClsListApplicationsBody,
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> ClsApplicationListResponse:
    apps = await server.app_runtime.agent_registry.cls_observability.list_applications(
        region=body.region,
        access_type=body.access_type,
        application_name=body.application_name,
        secret_id=body.secret_id,
        secret_key=body.secret_key,
    )
    return ClsApplicationListResponse(applications=[_to_cls_app_item(app) for app in apps])


@router.post(
    "/cls/applications", summary="Create or reuse a Tencent Cloud CLS AgentObs application"
)
async def create_cls_application(
    body: ClsCreateApplicationBody,
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> ClsApplicationItem:
    app = await server.app_runtime.agent_registry.cls_observability.create_application(
        region=body.region,
        application_name=body.application_name,
        access_type=body.access_type,
        logset_id=body.logset_id,
        reuse_existing=body.reuse_existing,
        secret_id=body.secret_id,
        secret_key=body.secret_key,
    )
    return _to_cls_app_item(app)


@router.post(
    "/cls/api-keys", summary="Create a Tencent Cloud CLS AgentObs API Key for an application"
)
async def create_cls_api_key(
    body: ClsCreateApiKeyBody,
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> ClsApiKeyResponse:
    created = await server.app_runtime.agent_registry.cls_observability.create_api_key(
        region=body.region,
        application_id=body.application_id,
        api_key_name=body.api_key_name,
        secret_id=body.secret_id,
        secret_key=body.secret_key,
    )
    return ClsApiKeyResponse(**created.to_dict())


@router.post("/cls/test", summary="Test Tencent Cloud CLS observability connection")
async def test_cls_connection(
    body: ClsTestBody,
    _: Any = Depends(require_permission("observability")),
    server: Any = Depends(get_server),
) -> dict[str, Any]:
    return cast(
        dict[str, Any],
        await server.app_runtime.agent_registry.cls_observability.test_connection(
            region=body.region,
            endpoint=body.endpoint,
            topic_id=body.topic_id,
            use_internal_endpoint=body.use_internal_endpoint,
            auth_mode=body.auth_mode,
            api_key=body.api_key,
            secret_id=body.secret_id,
            secret_key=body.secret_key,
        ),
    )

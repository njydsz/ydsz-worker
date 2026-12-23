"""Module-level permission catalog and checks.

A permission is a module key (e.g. ``"browser"``, ``"users"``). Possessing a
key grants access to that module's management page and write/configure actions.
Read access and agent use in chat are never gated. ``admin`` bypasses all.

Categories mirror dashboard nav groups: ``settings`` / ``control`` / ``admin``.
``nav`` is the ungrouped pages that can be granted (chat stays ungated).
Admin keys may also carry a ``page`` so the picker can group by page / tab.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol


class PermissionUser(Protocol):
    @property
    def is_admin(self) -> bool: ...

    permissions: list[str]


@dataclass(frozen=True)
class PermissionDef:
    key: str
    category: str  # "settings" | "control" | "admin"
    label_zh: str
    label_en: str
    page: str = ""
    page_zh: str = ""
    page_en: str = ""
    extra_tabs: tuple[tuple[str, str], ...] = ()


def _p(
    key: str,
    category: str,
    label_zh: str,
    label_en: str,
    *,
    page: str = "",
    page_zh: str = "",
    page_en: str = "",
    extra_tabs: tuple[tuple[str, str], ...] = (),
) -> PermissionDef:
    return PermissionDef(key, category, label_zh, label_en, page, page_zh, page_en, extra_tabs)


PERMISSIONS: dict[str, PermissionDef] = {
    # Ungrouped pages. Default-on for new users. Chat is not a permission.
    "experts": _p("experts", "nav", "专家", "Experts"),
    "tasks": _p("tasks", "nav", "自动化", "Automation"),
    "token_usage": _p("token_usage", "nav", "Token 统计", "Token usage"),
    # --- settings (nav.settings) — listed & default-selected for new users ---
    # Personalization tabs. ``channels`` is also a sidebar item; the rest are
    # tabs on the personalization page. ``agent_plugins`` is per-agent plugin
    # switches — distinct from the admin ``plugins`` catalog.
    "skills": _p(
        "skills",
        "settings",
        "技能",
        "Skills",
        page="personalization",
        page_zh="个性化",
        page_en="Personalization",
    ),
    "subagents": _p(
        "subagents",
        "settings",
        "子智能体",
        "Subagents",
        page="personalization",
        page_zh="个性化",
        page_en="Personalization",
    ),
    "tools": _p(
        "tools",
        "settings",
        "工具",
        "Tools",
        page="personalization",
        page_zh="个性化",
        page_en="Personalization",
    ),
    "agent_plugins": _p(
        "agent_plugins",
        "settings",
        "插件",
        "Plugins",
        page="personalization",
        page_zh="个性化",
        page_en="Personalization",
    ),
    "mbti": _p(
        "mbti",
        "settings",
        "MBTI",
        "MBTI",
        page="personalization",
        page_zh="个性化",
        page_en="Personalization",
    ),
    "memory": _p(
        "memory",
        "settings",
        "记忆",
        "Memory",
        page="personalization",
        page_zh="个性化",
        page_en="Personalization",
    ),
    "channels": _p("channels", "settings", "通道", "Channels"),
    "connectors": _p("connectors", "settings", "连接器", "Connectors"),
    "skill_packages": _p("skill_packages", "settings", "技能包", "Skill Packages"),
    "knowledge_bases": _p("knowledge_bases", "settings", "知识库", "Knowledge Base"),
    # --- control (nav.control) — page/tab labels ---
    "terminal": _p("terminal", "control", "工作台/终端", "Workbench / Terminal"),
    "browser": _p("browser", "control", "工作台/浏览器", "Workbench / Browser"),
    "desktop": _p("desktop", "control", "远程桌面", "Remote Desktop"),
    "mobile": _p("mobile", "control", "远程手机", "Remote Phone"),
    # --- admin: grouped by page, chip = tab title ---
    "users": _p(
        "users",
        "admin",
        "用户管理",
        "User management",
        page="users",
        page_zh="用户",
        page_en="Users",
    ),
    "sso": _p(
        "sso",
        "admin",
        "单点登录",
        "Single sign-on",
        page="users",
        page_zh="用户",
        page_en="Users",
    ),
    "providers": _p(
        "providers",
        "admin",
        "云端",
        "Cloud",
        page="models",
        page_zh="模型",
        page_en="Models",
    ),
    "ollama_models": _p(
        "ollama_models",
        "admin",
        "Ollama",
        "Ollama",
        page="models",
        page_zh="模型",
        page_en="Models",
    ),
    "onnx_models": _p(
        "onnx_models",
        "admin",
        "ONNX",
        "ONNX",
        page="models",
        page_zh="模型",
        page_en="Models",
    ),
    "storage_backends": _p("storage_backends", "admin", "存储", "Storage"),
    "memory_defaults": _p("memory_defaults", "admin", "记忆", "Memory"),
    "plugins": _p(
        "plugins",
        "admin",
        "已安装",
        "Installed",
        page="plugins",
        page_zh="插件",
        page_en="Plugins",
    ),
    "themes": _p(
        "themes",
        "admin",
        "已安装主题",
        "Installed themes",
        page="plugins",
        page_zh="插件与主题",
        page_en="Plugins & Themes",
    ),
    "user_groups": _p(
        "user_groups",
        "admin",
        "用户分组",
        "Groups",
        page="users",
        page_zh="用户",
        page_en="Users",
    ),
    "security": _p(
        "security",
        "admin",
        "防护策略",
        "Policy",
        page="security",
        page_zh="安全防护",
        page_en="Security",
    ),
    "admin_console": _p(
        "admin_console",
        "admin",
        "审计日志",
        "Audit log",
        page="security",
        page_zh="安全防护",
        page_en="Security",
    ),
    "app_config": _p(
        "app_config",
        "admin",
        "应用配置",
        "App config",
        page="advanced",
        page_zh="应用设置",
        page_en="App settings",
    ),
    "envs": _p(
        "envs",
        "admin",
        "环境变量",
        "Environment",
        page="advanced",
        page_zh="应用设置",
        page_en="App settings",
    ),
    "search": _p(
        "search",
        "admin",
        "搜索引擎",
        "Search engines",
        page="models",
        page_zh="模型",
        page_en="Models",
    ),
    "knowledge_settings": _p(
        "knowledge_settings",
        "admin",
        "知识库设置",
        "Knowledge-base settings",
        page="advanced",
        page_zh="应用设置",
        page_en="App settings",
    ),
    "voice": _p(
        "voice",
        "admin",
        "语音模型",
        "Voice models",
        page="models",
        page_zh="模型",
        page_en="Models",
    ),
    "observability": _p(
        "observability",
        "admin",
        "可观测",
        "Observability",
        page="advanced",
        page_zh="应用设置",
        page_en="App settings",
    ),
    "backup": _p(
        "backup",
        "admin",
        "备份与恢复",
        "Backup & restore",
        page="advanced",
        page_zh="应用设置",
        page_en="App settings",
    ),
    "tls": _p(
        "tls",
        "admin",
        "HTTPS",
        "HTTPS",
        page="advanced",
        page_zh="应用设置",
        page_en="App settings",
    ),
    "update": _p(
        "update",
        "admin",
        "应用更新",
        "Updates",
        page="advanced",
        page_zh="应用设置",
        page_en="App settings",
    ),
    "captcha": _p(
        "captcha",
        "admin",
        "登录验证码",
        "Login captcha",
        page="advanced",
        page_zh="应用设置",
        page_en="App settings",
    ),
}

ALL_PERMISSION_KEYS: set[str] = set(PERMISSIONS)

# Pre-checked for new users. Stored explicitly — not granted unless written.
# ``nav`` pages used to be open to everyone, so they stay in the default set.
BASELINE_PERMISSIONS: set[str] = {
    key for key, p in PERMISSIONS.items() if p.category in {"settings", "nav"}
}


_PLUGIN_APP_PERMISSION_RE = re.compile(
    r"^plugin_app:[a-z0-9][a-z0-9_-]{0,63}:[a-z0-9][a-z0-9_-]{0,47}$"
)


def is_plugin_app_permission(key: str) -> bool:
    """True for a dynamically granted plugin app permission key."""
    return _PLUGIN_APP_PERMISSION_RE.fullmatch(key) is not None


def is_known_permission(key: str) -> bool:
    return key in PERMISSIONS or is_plugin_app_permission(key)


def expand_permission_grants(keys: list[str]) -> list[str]:
    """Validate and dedupe a grant list, keeping plugin-app keys as-is."""
    return validate_permission_keys(keys)


def assert_can_assign_permissions(actor: PermissionUser, permissions: list[str]) -> None:
    """Non-admin actors may only grant permissions they themselves hold."""
    from ydsz.infra.errors import ErrorCode, YdszError  # noqa: PLC0415

    if actor.is_admin:
        return
    held = set(expand_permission_grants(list(actor.permissions or [])))
    missing = sorted(set(expand_permission_grants(permissions)) - held)
    if missing:
        raise YdszError(
            ErrorCode.FORBIDDEN,
            "cannot grant permissions you do not hold",
            details={"missing": missing},
        )


def user_has_permission(user: PermissionUser, key: str) -> bool:
    """Return True if ``user`` may access the module ``key``.

    Unknown keys are denied. ``admin`` bypasses everything.
    """
    if user.is_admin:
        return True
    if not is_known_permission(key):
        return False
    return key in (user.permissions or [])


def validate_permission_keys(keys: list[str]) -> list[str]:
    """Return a deduped list or raise ``ValueError`` on unknown keys."""
    unknown = sorted({k for k in keys if not is_known_permission(k)})
    if unknown:
        raise ValueError(f"unknown permission keys: {unknown}")
    seen: set[str] = set()
    out: list[str] = []
    for k in keys:
        if k not in seen:
            seen.add(k)
            out.append(k)
    return out


def effective_permissions(user: PermissionUser) -> list[str]:
    """Permissions to expose on ``/auth/me`` / login (admin gets the full catalog)."""
    if user.is_admin:
        return sorted(ALL_PERMISSION_KEYS)
    return list(user.permissions or [])

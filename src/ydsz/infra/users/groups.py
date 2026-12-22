"""User-group visibility grants.

Minimal implementation for resources that do not yet support group grants:
an empty grant table means every resource keeps its owner / shared visibility.
The full user-group feature builds on this module.
"""

from __future__ import annotations

from typing import Any

RESOURCE_KNOWLEDGE_BASE = "knowledge_base"


def group_visibility_sql(resource_type: str, column: str) -> str:
    """SQL predicate that is true when the resource has no group grant rows."""
    _ = (resource_type, column)
    return "1 = 1"


class GroupAccess:
    """Manage per-resource group grants."""

    def __init__(self, repos: Any) -> None:
        self._repos = repos

    def clear(self, resource_type: str, resource_key: str) -> None:
        _ = (resource_type, resource_key)

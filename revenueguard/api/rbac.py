"""Deny-by-default Role-Based and Object-Level Access Control (RBAC)."""
from __future__ import annotations

from enum import Enum
from typing import Any

from revenueguard.api.security import Principal


class Role(str, Enum):
    VIEWER = "Viewer"
    ANALYST = "Analyst"
    MANAGER = "Manager"
    ADMIN = "Admin"


VALID_ROLES = {r.value for r in Role}


class PermissionDenied(PermissionError):
    """Raised when an authenticated principal lacks action or object permission."""


# Action-level RBAC matrix (deny by default)
ACTION_PERMISSIONS: dict[str, set[str]] = {
    "cases:read": {Role.VIEWER.value, Role.ANALYST.value, Role.MANAGER.value, Role.ADMIN.value},
    "cases:update_assigned": {Role.ANALYST.value, Role.MANAGER.value},
    "cases:assign": {Role.MANAGER.value},
    "cases:brief": {Role.VIEWER.value, Role.ANALYST.value, Role.MANAGER.value},
    "proposals:read": {Role.VIEWER.value, Role.ANALYST.value, Role.MANAGER.value},
    "proposals:create": {Role.ANALYST.value, Role.MANAGER.value},
    "proposals:decide": {Role.MANAGER.value},  # Admin explicitly excluded (separation of duties)
    "exports:read": {Role.VIEWER.value, Role.ANALYST.value, Role.MANAGER.value},
    "controls:read": {Role.VIEWER.value, Role.ANALYST.value, Role.MANAGER.value, Role.ADMIN.value},
    "etl:read": {Role.VIEWER.value, Role.ANALYST.value, Role.MANAGER.value, Role.ADMIN.value},
    "admin:users": {Role.ADMIN.value},
}


def require_action(principal: Principal, action: str) -> None:
    """Enforce action-level RBAC; deny by default for unknown actions or roles."""
    allowed = ACTION_PERMISSIONS.get(action, set())
    if principal.role not in allowed:
        raise PermissionDenied(f"Role '{principal.role}' is not permitted for '{action}'.")


def require_case_update_access(principal: Principal, case_row: dict[str, Any], new_assignee: str | None) -> None:
    """Enforce object-level case update policy: Analysts only update cases assigned to them."""
    require_action(principal, "cases:update_assigned")
    if principal.role == Role.ANALYST.value:
        current_assignee = (case_row.get("assignee") or "").strip()
        if current_assignee.casefold() != principal.username.casefold():
            raise PermissionDenied("Analysts may only update cases assigned to themselves.")
        if new_assignee is not None and new_assignee.strip().casefold() != principal.username.casefold():
            raise PermissionDenied("Analysts cannot reassign cases to other users.")
    elif principal.role == Role.MANAGER.value:
        return
    else:
        raise PermissionDenied(f"Role '{principal.role}' cannot update cases.")


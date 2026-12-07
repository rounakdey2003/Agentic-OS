from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable
from sqlalchemy.orm import Session

from app.policies.guard import validate_tool_permission


@dataclass
class RegisteredTool:
    name: str
    description: str
    permission_required: str
    is_sensitive: bool
    handler: Callable[..., dict[str, Any]]


class ToolRegistry:
    """Permission-controlled registry of executable backend tools for specialized agents."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(
        self,
        name: str,
        description: str,
        permission_required: str,
        is_sensitive: bool = False,
    ):
        def decorator(fn: Callable[..., dict[str, Any]]):
            self._tools[name] = RegisteredTool(
                name=name,
                description=description,
                permission_required=permission_required,
                is_sensitive=is_sensitive,
                handler=fn,
            )
            return fn

        return decorator

    def execute(
        self,
        tool_name: str,
        agent_permissions: list[str],
        db: Session,
        **kwargs: Any,
    ) -> dict[str, Any]:
        tool = self._tools.get(tool_name)
        if not tool:
            raise ValueError(f"Tool '{tool_name}' is not registered.")
        if not validate_tool_permission(agent_permissions, tool.permission_required):
            raise PermissionError(
                f"Agent lacks required permission '{tool.permission_required}' to invoke '{tool_name}'."
            )
        return tool.handler(db=db, **kwargs)

    def list_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "permission_required": t.permission_required,
                "is_sensitive": t.is_sensitive,
            }
            for t in self._tools.values()
        ]


tool_registry = ToolRegistry()


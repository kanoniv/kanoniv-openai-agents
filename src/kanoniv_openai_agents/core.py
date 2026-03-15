"""Core delegation primitives for OpenAI Agents SDK."""

import json
import functools
from datetime import datetime, timezone, timedelta
from typing import Any, Callable, Optional

from kanoniv_agent_auth import (
    AgentKeyPair,
    AgentIdentity,
    Delegation,
    Invocation,
    verify_invocation,
)


def delegated_tool(actions: list[str] | None = None, require_cost: bool = False, require_resource: bool = False):
    """Decorator: mark a tool function with delegation metadata.

    Usage:
        @delegated_tool(actions=["web_search"], require_cost=True)
        def web_search(query: str, cost: float = 0) -> str:
            return search(query)
    """
    def decorator(func):
        func._delegation_actions = actions or [func.__name__]
        func._delegation_require_cost = require_cost
        func._delegation_require_resource = require_resource

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            return func(*args, **kwargs)

        wrapper._delegation_actions = func._delegation_actions
        wrapper._delegation_require_cost = func._delegation_require_cost
        wrapper._delegation_require_resource = func._delegation_require_resource
        return wrapper
    return decorator


class DelegatedRunner:
    """Root authority that manages agents, tools, and delegation verification.

    Usage:
        runner = DelegatedRunner(root_keypair)
        runner.authorize_agent(agent, actions=["search"], max_cost=5.0)
        runner.register_tool(search_func)
        result = runner.run_tool(agent, "search", {"query": "AI", "cost": 0.5})
    """

    def __init__(self, root_keypair: AgentKeyPair):
        self.root_keypair = root_keypair
        self.root_identity = root_keypair.identity()
        self.delegations: dict[str, Delegation] = {}
        self._revoked: set[str] = set()
        self.audit_log: list[dict] = []
        self.tools: dict[str, Callable] = {}

    @property
    def root_did(self) -> str:
        return self.root_identity.did

    def register_tool(self, tool_func: Callable):
        """Register a tool function for execution."""
        self.tools[tool_func.__name__] = tool_func
        return tool_func

    def authorize_agent(
        self,
        agent_keypair: AgentKeyPair,
        actions: list[str] | None = None,
        max_cost: float | None = None,
        expires_in_hours: int | None = None,
    ) -> Delegation:
        """Delegate authority from root to an agent."""
        caveats = _build_caveats(actions, max_cost, expires_in_hours)
        delegation = Delegation.create_root(
            self.root_keypair, agent_keypair.identity().did, json.dumps(caveats)
        )
        self.delegations[agent_keypair.identity().did] = delegation
        return delegation

    def handoff(
        self,
        from_keypair: AgentKeyPair,
        to_keypair: AgentKeyPair,
        actions: list[str] | None = None,
        max_cost: float | None = None,
    ) -> Delegation:
        """Agent-to-agent handoff with sub-delegation."""
        from_did = from_keypair.identity().did
        parent = self.delegations.get(from_did)
        if parent is None:
            raise ValueError(f"Agent {from_did} has no delegation.")
        caveats = _build_caveats(actions, max_cost)
        delegation = Delegation.delegate(
            from_keypair, to_keypair.identity().did, json.dumps(caveats), parent
        )
        self.delegations[to_keypair.identity().did] = delegation
        return delegation

    def run_tool(
        self,
        agent_keypair: AgentKeyPair,
        tool_name: str,
        args: dict | None = None,
    ) -> Any:
        """Execute a tool with delegation verification."""
        tool = self.tools.get(tool_name)
        if tool is None:
            raise ValueError(f"Unknown tool: {tool_name}")

        agent_did = agent_keypair.identity().did
        delegation = self.delegations.get(agent_did)
        if delegation is None:
            raise ValueError(f"Agent {agent_did} has no delegation.")

        if delegation.content_hash() in self._revoked:
            raise ValueError(f"Delegation revoked for agent {agent_did}")

        args = args or {}
        if hasattr(tool, "_delegation_require_cost") and tool._delegation_require_cost and "cost" not in args:
            raise ValueError(f"Tool '{tool_name}' requires 'cost'.")
        if hasattr(tool, "_delegation_require_resource") and tool._delegation_require_resource and "resource" not in args:
            raise ValueError(f"Tool '{tool_name}' requires 'resource'.")

        action = tool._delegation_actions[0] if hasattr(tool, "_delegation_actions") else tool_name
        invocation = Invocation.create(agent_keypair, action, json.dumps(args), delegation)
        result = verify_invocation(invocation, agent_keypair.identity(), self.root_identity)

        self.audit_log.append({
            "agent_did": agent_did,
            "tool": tool_name,
            "action": action,
            "args": args,
            "depth": result[3],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

        return tool(**args, _delegation_proof=result)

    def revoke(self, agent_keypair: AgentKeyPair):
        """Revoke an agent's delegation."""
        did = agent_keypair.identity().did
        delegation = self.delegations.get(did)
        if delegation:
            self._revoked.add(delegation.content_hash())


def _build_caveats(
    actions=None, max_cost=None, expires_in_hours=None,
):
    caveats = []
    if actions:
        caveats.append({"type": "action_scope", "value": actions})
    if max_cost is not None:
        caveats.append({"type": "max_cost", "value": max_cost})
    if expires_in_hours is not None:
        expiry = (
            datetime.now(timezone.utc) + timedelta(hours=expires_in_hours)
        ).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        caveats.append({"type": "expires_at", "value": expiry})
    return caveats

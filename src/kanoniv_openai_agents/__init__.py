"""Cryptographic identity and delegation for OpenAI Agents SDK.

    pip install kanoniv-openai-agents

Usage:

    from kanoniv_openai_agents import DelegatedRunner, delegated_tool
    from kanoniv_agent_auth import AgentKeyPair

    root = AgentKeyPair.generate()
    runner = DelegatedRunner(root)

    agent = AgentKeyPair.generate()
    runner.authorize_agent(agent, actions=["search"], max_cost=5.0)

    @delegated_tool(actions=["search"], require_cost=True)
    def search(query: str, cost: float = 0) -> str:
        return do_search(query)

    runner.register_tool(search)
    runner.run_tool(agent, "search", {"query": "AI", "cost": 0.5})
"""

from kanoniv_openai_agents.core import (
    DelegatedRunner,
    delegated_tool,
)

__all__ = [
    "DelegatedRunner",
    "delegated_tool",
]

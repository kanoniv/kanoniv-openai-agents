"""kanoniv-openai-agents demo: delegation, handoff, and revocation.

Run: python examples/demo.py
"""

from kanoniv_agent_auth import AgentKeyPair
from kanoniv_openai_agents import DelegatedRunner, delegated_tool


def main():
    print("=== kanoniv-openai-agents Demo ===\n")

    human = AgentKeyPair.generate()
    runner = DelegatedRunner(human)
    orchestrator = AgentKeyPair.generate()
    search_agent = AgentKeyPair.generate()
    print(f"Human:        {runner.root_did}")
    print(f"Orchestrator: {orchestrator.identity().did}")
    print(f"Search Agent: {search_agent.identity().did}")

    @delegated_tool(actions=["web_search"], require_cost=True)
    def web_search(query, cost, _delegation_proof=None, **kw):
        return f"Results for: {query}"

    @delegated_tool(actions=["code_exec"])
    def code_exec(code, _delegation_proof=None, **kw):
        return f"Executed: {code}"

    runner.register_tool(web_search)
    runner.register_tool(code_exec)

    runner.authorize_agent(orchestrator, actions=["web_search", "code_exec"], max_cost=10.0)
    print("\n[1] Orchestrator authorized: web_search, code_exec (max $10)")

    runner.handoff(orchestrator, search_agent, actions=["web_search"], max_cost=3.0)
    print("[2] Handoff to search agent: web_search only (max $3)")

    result = runner.run_tool(search_agent, "web_search", {"query": "AI agents", "cost": 0.5})
    print(f"\n[3] Search agent searched: {result}")

    print("\n[4] Search agent tries code_exec...")
    try:
        runner.run_tool(search_agent, "code_exec", {"code": "print('hello')", "cost": 0})
    except ValueError as e:
        print(f"    DENIED: {e}")

    result = runner.run_tool(orchestrator, "code_exec", {"code": "print('hello')", "cost": 0})
    print(f"\n[5] Orchestrator ran code: {result}")

    print("\n[6] Search agent tries $5 search (over $3 cap)...")
    try:
        runner.run_tool(search_agent, "web_search", {"query": "expensive", "cost": 5.0})
    except ValueError as e:
        print(f"    DENIED: {e}")

    print(f"\nAudit: {len(runner.audit_log)} verified calls. Done.")


if __name__ == "__main__":
    main()

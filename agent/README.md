# agent

The agent code is in `../src/dispute_agent` (LangGraph + LangChain). Tests are in `../tests/agent`.

Flow: intake → account lookup → open case → verify identity → gather evidence → calculate → draft → verify → submit, with a hand-off from any step.

What the model does: classifies the message and gives a second opinion on the proposal. What code does: every money figure, tier, queue choice, policy citation and customer template. The model can only add caution (a vulnerability signal from the model, the message keywords or the account each hands the case to a person).

```bash
uv sync --extra dev --extra agent
uv run python scripts/run_agent_demo.py                  # stub model: free, offline, synthetic customers
set -a; source .env; set +a                              # your Anthropic key lives only in .env
uv run python scripts/run_agent_demo.py --model claude   # real Claude; set a spend limit in the Anthropic Console first
```

Cost guards in `ClaudeModel`: temperature 0, 400 max output tokens, 30 s timeout, a hard cap on calls, and token usage recorded. The agent and verifier models must differ (`ANTHROPIC_AGENT_MODEL`, `ANTHROPIC_VERIFIER_MODEL`). Prompts are files in `src/dispute_agent/prompts/`; a hash of them is written to each case as a note.

Not built yet: policy retrieval (a fixed citation table stands in), the real billing/metering sources (synthetic accounts stand in), MCP packaging of the connector, polling for approval and the notification step, the evaluation datasets and judge.

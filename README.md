# Billing Dispute Agent V2

An AI agent that works domestic and micro-business energy billing disputes from first contact to resolution. It gathers evidence, recalculates bills, cites the policy it relied on and proposes a fix. It acts on its own only for small, reversible outcomes that favour the customer; every rejection, large adjustment, exception, vulnerable-customer case and final response goes to a person.

## Status

Planning. The product requirements are drafted; no application code exists yet.

## Documentation

| Document | Description |
| --- | --- |
| [prototype/crm/index.html](prototype/crm/index.html) | Clickable DisputeDesk CRM prototype (open in a browser; synthetic data) |
| [docs/PRD.md](docs/PRD.md) | Product requirements: scope, autonomy tiers, functional requirements, architecture, safety, rollout, DisputeDesk custom CRM |
| [docs/Billing-Dispute-Agent-PRD.docx](docs/Billing-Dispute-Agent-PRD.docx) | Word version of the plain-English reference PRD, for sharing and review |
| [docs/Billing-Dispute-Agent-LLD.docx](docs/Billing-Dispute-Agent-LLD.docx) | Low level design: components, state machine, data model, connector contracts, calculation, approval engine, RAG, guardrails, testing and traceability |

## Repository layout

```text
.
├── README.md        Project overview
├── docs/
│   ├── PRD.md       Product requirements document
│   ├── Billing-Dispute-Agent-PRD.docx   Word version of the plain-English PRD (17 sections)
│   └── Billing-Dispute-Agent-LLD.docx   Low level design derived from the PRD (20 sections), orchestration on LangGraph
└── .gitignore
```

## Conventions

- Documents are Markdown; diagrams use [Mermaid](https://mermaid.js.org/) so they diff cleanly and render on GitHub and in VS Code.
- Decisions and thresholds that are still open are listed in section 11 of the PRD. Update the PRD, not chat history, when they are settled.
- Keep customer data and credentials out of the repo; `.gitignore` covers common secret files.
- **Anthropic API key:** copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY` there. Set a monthly spend limit in the Anthropic Console first. `.env` is git-ignored and must never be committed, pasted into chat or issues, or placed in the DisputeDesk application code. Only the agent service uses the key; the CRM never needs it. On Render the key is set as a secret environment variable in the service settings, not in a file or the repo.

## Development

The deterministic core (calculation, approval tiers, proposal hash, state machine, audit chain) lives in `src/dispute_core` with tests in `tests/`. It uses no model, network or database.

```bash
uv sync --extra dev --extra agent   # installs exactly what uv.lock pins into .venv
uv run pytest
```

Without uv: `python3 -m venv .venv && .venv/bin/pip install -e ".[dev]" && .venv/bin/python -m pytest`.

The agent (Step 3) is in `src/dispute_agent`; see `agent/README.md` for the offline demo and how to switch to Claude.

The reviewer screen in `web/` is plain TypeScript built with Vite (no UI framework); see `web/README.md`. Its `package-lock.json` pins the npm packages.

Approval limits are in `config/limits.yaml` (PRD starting values, pending Finance and Compliance sign-off). The DisputeDesk API is in `src/disputedesk` (see `crm/README.md` to run it). `agent/` is a placeholder for Step 3; `web/` holds an empty Vite and TypeScript project.

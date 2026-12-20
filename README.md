# Billing Dispute Agent V2

An AI agent that works domestic and micro-business energy billing disputes from first contact to resolution. It gathers evidence, recalculates bills, cites the policy it relied on and proposes a fix. It acts on its own only for small, reversible outcomes that favour the customer; every rejection, large adjustment, exception, vulnerable-customer case and final response goes to a person.

## Status

Planning. The product requirements are drafted; no application code exists yet.

## Documentation

| Document | Description |
| --- | --- |
| [docs/PRD.md](docs/PRD.md) | Product requirements: scope, autonomy tiers, functional requirements, architecture, safety, rollout, Salesforce case management |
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

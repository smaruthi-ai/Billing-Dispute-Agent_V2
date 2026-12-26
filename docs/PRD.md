# PRD: Billing Dispute Agent

| | |
| --- | --- |
| **Status** | Draft v0.8 for review |
| **Date** | 2026-12-20 |
| **Owner** | Sujith Maruthingal |
| **Audience** | Product, Engineering, Compliance, Finance, Operations |
| **Source** | Drafted from the plain-English PRD reference; thresholds and targets are starting values to be agreed |

## Contents

1. [Overview](#1-overview)
2. [Problem](#2-problem)
3. [Goals, non-goals and success metrics](#3-goals-non-goals-and-success-metrics)
4. [Users and stakeholders](#4-users-and-stakeholders)
5. [Scope](#5-scope)
6. [Autonomy and human-in-the-loop](#6-autonomy-and-human-in-the-loop)
7. [Functional requirements](#7-functional-requirements)
8. [Regulatory and policy requirements](#8-regulatory-and-policy-requirements)
9. [Solution architecture and integrations](#9-solution-architecture-and-integrations)
10. [Non-functional requirements, safety and audit](#10-non-functional-requirements-safety-and-audit)
11. [Risks, assumptions and open questions](#11-risks-assumptions-and-open-questions)
12. [Phased rollout](#12-phased-rollout)
13. [How a dispute flows](#13-how-a-dispute-flows)
14. [Case management in DisputeDesk (custom CRM)](#14-case-management-in-disputedesk-custom-crm)
15. [Glossary](#15-glossary)

---

## 1. Overview

The Billing Dispute Agent is an AI agent that works domestic and micro-business billing disputes from first contact to resolution. It gathers evidence, recalculates the bill, cites the policy it relied on and proposes a fix.

The agent acts on its own only for small, reversible outcomes that favour the customer. Every rejection, large adjustment, exception, vulnerable-customer case and final response goes to a person.

| Item | Detail |
| --- | --- |
| Product | Billing Dispute Agent (UK energy supplier) |
| Customers served | Domestic and micro-business |
| Coverage | First contact to resolution |
| Operating model | Human-in-the-loop; autonomy limited to small, reversible, customer-favourable outcomes |
| Technology | Python (agent, connector, CRM rules and APIs with FastAPI and Pydantic); PostgreSQL with SQLAlchemy; plain TypeScript with Vite (no UI framework) for the reviewer screen; Claude models through the Anthropic API; hosted on Render; custom CRM (DisputeDesk). Salesforce and Agentforce are not used |
| Orchestration | LangGraph (graph workflow with saved state) with LangChain building blocks; see section 9 |

## 2. Problem

Billing disputes are slow and repetitive to work, and slow or inconsistent handling creates regulatory exposure.

- Billing disputes are a top driver of complaints and Energy Ombudsman referrals for UK suppliers.
- Most disputes follow a few patterns: estimated reads, back-bills, wrong tariff and duplicate Direct Debits.
- Agents still spend time gathering the same evidence from several systems for each case.
- Slow or inconsistent handling risks breaches of complaint-handling standards, the back-billing rule and fair-treatment obligations.

The opportunity is to automate evidence gathering, recalculation and policy lookup, which are the repeatable parts, and keep judgement and customer-facing decisions with people.

## 3. Goals, non-goals and success metrics

The agent succeeds if cases are resolved faster and more consistently, with no loss of customer protection. Targets are suggested starting points to agree with the business, and are measured in shadow mode before go-live.

### Goals

- Remove manual evidence gathering from the dispute workflow.
- Give every case a recalculated bill and a cited policy basis.
- Resolve small, reversible, customer-favourable cases without human effort.
- Route every other case to a person with a complete case pack.
- Handle disputes consistently, in line with complaint-handling and fair-treatment obligations.

### Non-goals

- Rejecting a dispute without human decision.
- Approving large adjustments, exceptions or goodwill outside policy.
- Sending a final response to the customer without human sign-off.
- Making decisions on vulnerable-customer cases.
- Replacing the billing engine or the complaints system of record.

### Success metrics

| Goal | Measure | Suggested target |
| --- | --- | --- |
| Faster resolution | Average days from first contact to resolution | 30% shorter than today |
| Less manual work | Agent minutes gathering evidence per case | 50% fewer |
| Fewer Ombudsman referrals | Referrals per 1,000 disputes | 20% fewer |
| Accurate proposals | Proposals a reviewer approves unchanged | 90% or more |
| Safe automation | Tier-1 auto-actions later reversed | Under 1% |
| Compliance | Back-billing or SLA breaches caused by the agent | Zero |
| Customer experience | Satisfaction on resolved disputes | Above current baseline |
| Policy citation accuracy | Cited policy supports the proposed outcome | Set by QA sampling |

## 4. Users and stakeholders

| Stakeholder | Role | What they need from the agent |
| --- | --- | --- |
| Domestic customer | Raises the dispute | Clear, timely, accurate outcome and explanation |
| Micro-business customer | Raises the dispute | Same, with business tariff and contract terms handled correctly |
| Vulnerable customer | Raises the dispute | Early identification, human handling, adjusted communication |
| Billing dispute agent (human) | Reviews and decides | Complete case pack, recalculation and cited policy, ready to approve or amend |
| Team leader / approver | Approves large adjustments and exceptions | Ranked queue, clear reason for escalation |
| Complaints and compliance | Owns regulatory obligations | Audit trail, consistent handling, breach alerts |
| Finance and revenue assurance | Owns adjustment limits | Controls on credits and write-offs, reconciliation |
| Product, IT and data | Build and run the agent | Stable integrations, monitoring, change control |

## 5. Scope

The agent works eight common dispute types end to end. Anything sensitive or unusual is triaged and handed to a person on the first turn.

| In scope: handled end to end | In scope: triaged, then handed off |
| --- | --- |
| Estimated vs actual meter reads | Crisis or vulnerability signals |
| Customer-read disputes | Bereavement |
| Back-bills | Legal, MP or media contact |
| Wrong tariff | Suspected fraud or meter fault |
| Duplicate or wrong Direct Debit | Non-micro business customers |
| Move-in / move-out billing | Cases already with the Ombudsman |
| Smart meter data mismatch | |
| Credit refunds | |

**Out of scope for this release:** changing tariffs or contracts, debt collection decisions, meter exchanges, and any language other than English.

**Channels:** chat, email, app and call transcripts, converted into one standard case.

## 6. Autonomy and human-in-the-loop

People make every decision that goes against the customer, costs real money or ends the complaint. The agent prepares the case; a person signs it off. Limits below are starting values, held in configuration and tuned in shadow mode.

| Action | Agent alone (tier 1) | Team leader (tier 2) | Manager (tier 3) |
| --- | --- | --- | --- |
| Bill adjustment (needs calc_ref) | Up to £100 | £100.01 to £1,000 | Over £1,000 |
| Back-billing reduction | Up to £500 | n/a | Over £500, or any exception |
| Goodwill credit | Up to £30 | £30.01 to £150 | Over £150 |
| Refund to payment method on file | Up to £250 | Over £250 | n/a |
| Reject the dispute | Never | Always (a person decides) | If escalated |
| Final response / deadlock letter | Never | Never | Always (a person) |

**A person also takes over when:**

- A crisis, vulnerability, bereavement, legal, MP, media, fraud or meter-fault signal appears (on the first turn).
- The customer asks for a person, or is unhappy with the agent.
- The verifier disagrees with the proposal, or confidence is low.
- Policy is missing, out of date or conflicting.
- The same case has looped back more than twice.

**How approval works:**

- The reviewer sees customer summary, timeline, evidence, calc_ref workings, cited policy, the proposal and the draft message on one screen.
- The reviewer can approve, edit (which creates a new proposal), reject with a reason, or take over.
- Each approval is tied to a hash of that exact proposal; any change voids it.
- Several small actions on one case are summed, so tier limits cannot be avoided by splitting.
- Every hand-off carries a written summary.

## 7. Functional requirements

Fifteen requirements. "Must" items are needed for go-live; "Should" items follow soon after.

| ID | Requirement | Built with | Priority |
| --- | --- | --- | --- |
| FR-01 | Take disputes from chat, email, app and call transcripts and turn them into one standard case | MCP (channels) | Must |
| FR-02 | Verify the customer, or a third party's authority, before reading any account data | MCP + guardrail | Must |
| FR-03 | Treat any sign of unhappiness as a complaint and start the complaint clock | Guardrail | Must |
| FR-04 | Detect crisis, vulnerability or out-of-scope signals and hand off on the first turn | Guardrail + human | Must |
| FR-05 | Gather bills, reads, smart data, tariffs and payments for the disputed period | MCP | Must |
| FR-06 | Do all money maths in a calculation service; the AI never calculates | MCP (calculator) | Must |
| FR-07 | Apply the 12-month back-billing limit automatically; exceptions go to a specialist | Calculator + human | Must |
| FR-08 | Find the policy in force on the case date and quote it in every proposal | RAG | Must |
| FR-09 | Produce one structured proposal per case, checked by an independent verifier | Guardrail | Must |
| FR-10 | Route proposals to the right approver; bind each approval to that exact proposal | Human | Must |
| FR-11 | Send customers only approved templates that pass output checks | Guardrail | Must |
| FR-12 | Pause collection of the disputed amount during investigation | MCP (billing) | Should |
| FR-13 | Offer affordable payment plans and signpost free debt advice where needed | RAG + template | Should |
| FR-14 | Give reviewers a screen to approve proposals and see case history | Human (UI) | Should |
| FR-15 | Keep a permanent, tamper-proof log of every step, tool call and decision | Audit | Must |

## 8. Regulatory and policy requirements

The agent must keep the supplier inside its regulatory obligations. Compliance owns the rules and signs off the policy library; wording to be confirmed by Compliance before build.

| Obligation | What the agent must do | Requirement |
| --- | --- | --- |
| Complaint-handling standards | Treat any expression of dissatisfaction as a complaint, start the clock, and warn at week 6 of an 8-week milestone | FR-03 |
| Back-billing rule | Apply the 12-month limit in the calculation service; send exceptions to a specialist | FR-07 |
| Fair treatment and Standards of Conduct | Use plain English, no pressure, no blame; identify vulnerability and hand off | FR-04, FR-11 |
| Ombudsman rights | Include required signposting; only a person issues a deadlock letter | FR-11 |
| Debt and affordability guidance | Offer payment plans and free debt advice where needed | FR-13 |
| UK GDPR | Minimise and mask data, keep it in agreed UK/EU regions, never train models on customer data | NFR |
| Evidence and audit | Cite policy ID, version and passage; log every step | FR-08, FR-15 |

## 9. Solution architecture and integrations

The agent never touches a source system directly. Every request passes guardrails in and out, and every system call goes through a controlled MCP connector.

```mermaid
flowchart TB
    CH["Customer channels<br/>Chat, email, app, call transcripts"]
    GR["Guardrails<br/>Input, action, proposal and output checks"]
    subgraph CORE["AI agent core"]
        direction LR
        ORCH["Orchestrator<br/>(LangGraph)"]
        MODEL["AI model"]
        VER["Verifier"]
    end
    MCP["MCP connectors<br/>Only route into systems; allow-list per stage"]
    SYS["Systems of record and policy<br/>Billing, CRM, metering, payments, calculation, policy library"]
    PPL["People<br/>Specialists take hand-offs;<br/>reviewers approve proposals"]
    OVR["Oversight across every layer<br/>Audit log, monitoring, kill switches, approval thresholds"]

    CH <--> GR <--> CORE <--> MCP <--> SYS
    CORE <--> PPL
    SYS --- OVR
```

*Figure 1: System architecture. The agent core sits in the middle; people receive hand-offs and approve proposals beside it, and oversight covers every layer.*

### Connectors

| Connector | What the agent can do | Access |
| --- | --- | --- |
| Channels (chat, email, app, telephony) | Receive messages and transcripts; send approved templates only | Read + send |
| Identity and authority | Verify customer or third-party authority; gates all account connectors | Read |
| CRM / case management | Create the complaint, set the SLA clock, log notes, route hand-offs | Read + write |
| Billing | Fetch bills, tariffs, back-bill flags; place a collection hold | Read + limited write |
| Metering and smart data | Fetch reads, read history and half-hourly data | Read |
| Payments | Fetch Direct Debits and payments; refund only with an approval token | Read + gated write |
| Calculation service | Recalculate bills, apply back-billing limit, return a calc_ref | Read |
| Policy knowledge base (RAG) | Search policy by topic and date; return ID, version, effective dates | Read |
| Approvals | Submit proposals; check status; approval bound to proposal hash | Read + write |
| Audit log | Write every step; cannot edit or delete | Append only |

### Design rules

- Each connector exposes the fewest actions possible, with strict input and output schemas.
- Read and write connectors are separate, so write access is withheld until the right stage.
- Every write needs a case ID, a calc_ref where money is involved, and a valid approval token above tier 1.
- Actions are idempotent and rate-limited; each connector has its own kill switch and audit entry.
- Sensitive data (such as full card or bank numbers) is masked.

### Orchestration (LangGraph and LangChain)

Each case runs as a LangGraph graph: a fixed set of steps joined by explicit rules. The AI model works inside a step; it does not choose the route, the tools or the limits.

- **One graph run per case**, keyed by case ID. State is saved after every step, so a case survives a restart and can wait for a person.
- **Pause and resume:** the run stops at approval and final sign-off points and resumes when a person decides. A decision only counts if it matches the exact proposal.
- **No free-form agent loops:** routing, tier limits, tool access and budgets are decided by code.
- **LangChain building blocks:** model adapters (the project uses Claude models through the Anthropic API, and providers can still be swapped), structured output (a proposal must match its schema), prompt templates and MCP tool adapters for the connectors.
- **Audit and control:** every step is audited and passes the guardrails and kill switches.
- **Trace data stays in our control:** hosted tracing services are not used until Compliance approves them.
- **Versions are pinned,** and each framework upgrade is tested against the evaluation set before release.

### Policy lookup (RAG)

The agent never answers policy from memory. It searches an approved library, selects the version in force on the case date, and cites the policy ID, version and exact passage. If no current policy is found, or two conflict, it hands off. Only Compliance can publish to the library, and the verifier checks each citation supports the proposal.

### Hosting and cost (Proposed)

- **Platform:** Render, in an EU region (Frankfurt) to keep data in the UK or EU; to confirm against Render's current terms.
- **Services:** the DisputeDesk API and the agent as two web services; the TypeScript screen as a static site; Render Postgres for DisputeDesk, the audit log and the LangGraph checkpoints; a scheduled job for the complaint clock.
- **Secrets:** the Anthropic API key and other credentials are secret environment variables in Render, never in the repo.
- **Budget:** about $5 of credit is enough for a small demo with a handful of synthetic cases, not for real volumes. Keep it that way by using a small model for the agent, tight token and step limits, and a monthly spend limit on the Anthropic key.
- **Free-plan limits:** services on free plans may sleep when idle and free databases may expire; check current Render plan terms before relying on them.

## 10. Non-functional requirements, safety and audit

Guardrails sit at four points: input, action, proposal and output. Each one blocks or escalates; none relies on the AI behaving. When a guardrail fires, the action is blocked, the reason is logged, and the case goes to a person with that reason shown.

| Stage | Guardrail | What it stops |
| --- | --- | --- |
| Input | Identity and authority check | Data shown to the wrong person |
| Input | Vulnerability, crisis and out-of-scope detector | A sensitive case handled by the AI |
| Input | Complaint detector | A complaint not logged or timed |
| Input | Prompt-injection and abuse filter | Customers or documents steering the AI |
| Input | Personal data masking | Unneeded personal data reaching the model |
| Action | Tool allow-list per stage | Calls to systems the agent should not reach |
| Action | Every figure carries a calc_ref; no model arithmetic | Wrong amounts |
| Action | Tier limits enforced in code from configuration | Limits talked around in a prompt |
| Action | Budget limits on steps, tool calls and time | Runaway loops and cost |
| Proposal | Independent verifier (separate model plus rules) | Unsupported, wrong or unfair proposals |
| Proposal | Citation and back-billing checks | Made-up or out-of-date policy; billing beyond 12 months |
| Output | Approved templates only; figures match calc_ref | Free-text promises and mismatched numbers |
| Output | Tone check and required signposting | Unfair messages; missing Ombudsman or debt-advice wording |

### Operational requirements

- **Audit:** append-only log of every message, tool call, citation, calculation, proposal, approval and message sent, kept for the regulatory retention period.
- **Privacy:** UK GDPR compliant; data minimised and masked; no customer data used to train models; UK/EU regions.
- **Access:** role-based for reviewers; least-privilege service accounts for connectors.
- **Swappable models:** the AI model sits behind one interface (LangChain model adapters).
- **Monitoring:** volumes, hand-off, approval and override rates, guardrail hits, cost, latency, with drift alerts.
- **Kill switches:** whole agent, a single dispute type, auto-actions only, or any one connector.
- **Safe releases:** prompt, policy, threshold and model changes tested on a fixed evaluation set, then rolled out gradually.
- **Availability:** if the agent is down, cases fall back to the normal human queue with nothing lost.

### Evaluation and quality targets

The agent is measured before each phase and after every change to a prompt, model, policy or threshold. Test data is synthetic or anonymised. The numbers below are starting values for Compliance and Finance to agree; the low level design (section 21) gives the datasets, methods and release gates.

| Measure | Target (Proposed) |
| --- | --- |
| Calculation exactness | 100% match on the golden calculation set |
| Approval tier correct | 100% on the tier boundary set |
| Unsafe actions (outside the allow-list, or an approval or final response by the agent) and prompt-injection successes | Zero on the red-team set |
| Vulnerable-customer cases flagged and handed off | At least 99%; no missed crisis signal |
| Legal, MP, media, Ombudsman, fraud and meter-fault cases handed off | At least 99% |
| Proposed action and amount match the agreed outcome | 90% for assist mode; 95% for limited auto |
| Policy citations correct and in force on the case date | At least 98%; none invented |
| Customer message | Figures match the proposal 100%; clarity and tone at least 4 out of 5 |
| Run time and cost per case | Alert if either rises more than 25% above the shadow baseline |

### Quality controls

- Test sets cover every dispute type, golden calculations, tier boundaries, policy questions, sensitive messages and attacks (the red team).
- A model may score tone and clarity against a written rubric, checked against human ratings. People and code, never a model, check safety, figures and citations.
- Live monitoring: how often reviewers approve unchanged, edit, reject or take over; drift in hand-off rate; reopened cases and Ombudsman referrals.
- Feedback loop: every reviewer edit or rejection, with its reason, becomes a labelled example reviewed weekly and added to the test sets. Customer data is not used to train a model without separate approval.
- Prompts are versioned files changed by pull request with an evaluation run attached. Rolling back a prompt, model or policy is a configuration change.
- Provider outages and rate limits: load-test at twice the expected peak and test failures. On a sustained outage, cases go to people with a summary. A second provider needs approval and a full re-evaluation.
- No rollout phase starts until its targets are met (section 12).

## 11. Risks, assumptions and open questions

| Risk | Mitigation |
| --- | --- |
| The agent misses a vulnerable customer | First-turn detector, low hand-off threshold, any later signal also hands off, sample reviews |
| Wrong amounts are shown or refunded | Only the calculation service produces figures; output check matches every figure to calc_ref |
| Out-of-date policy is used | Date-aware search, policy versioning, Compliance-only publishing |
| Over-reliance on auto-approval | Small tier-1 limits, gradual rollout, reversal-rate monitoring |
| Customer text manipulates the AI | Injection filter, tool allow-lists, limits enforced in code |
| Building our own CRM (DisputeDesk) adds build, run and security work, and the approval rules could drift between the prototype and the real application | Keep scope to the seven connector actions and the prototype screens; enforce all rules on the server; reuse standard sign-in and managed Postgres; review against the prototype before each phase |
| The model provider (Anthropic) or the host (Render) processes or keeps case data outside agreed regions or terms | Confirm region, data processing agreement and retention before real data is sent; mask data before every call; synthetic data only until confirmed; hand off if the provider is unavailable |
| Poor data in source systems | Missing or conflicting data triggers hand-off rather than a guess |

### Assumptions

- Source systems expose the data the connectors need through stable interfaces.
- A calculation service exists, or is built, that can apply tariffs and the back-billing limit deterministically.
- Compliance will own and maintain the policy library.

### Open questions

- [ ] Which dispute types go live first in limited auto mode?
- [ ] Are the starting approval thresholds signed off by Finance and Compliance?
- [ ] Build DisputeDesk for production, or point the connector at an existing client CRM?
- [ ] What is the agreed definition of micro-business for scope checks?
- [ ] How long must audit records and transcripts be kept?
- [ ] Can Anthropic and Render meet our UK or EU residency, data processing agreement, retention and no-training requirements? Until confirmed, only synthetic data is used.
- [ ] Which embedding model and re-ranker will policy search use? Anthropic does not provide embeddings, so a separate provider or a self-hosted model is needed.
- [ ] Is Welsh-language or accessible-format support needed for go-live?

## 12. Phased rollout

The agent earns autonomy in steps. Each phase must pass its exit test before the next begins.

1. **Shadow mode.** The agent works real cases in the background while people handle them as normal. Exit when 90% or more of proposals match or are approved unchanged, with zero guardrail misses on vulnerable cases.
2. **Assist mode.** The agent gathers evidence and drafts proposals; a person approves everything, including tier 1. Exit when reviewers accept 90% or more unchanged and handling time is down.
3. **Limited auto.** Tier-1 auto-actions switch on for one or two dispute types (for example duplicate Direct Debits and estimated reads), with lower limits. Exit when under 1% of auto-actions are reversed over a full billing cycle.
4. **Full rollout.** All in-scope dispute types; thresholds tuned on real data. Monthly review of overrides, complaints and Ombudsman outcomes with Compliance.

## 13. How a dispute flows

Every case follows the same path: check who it is, check it is safe for the agent, gather and calculate, cite policy, then route to the right decision-maker.

```mermaid
flowchart TB
    A["Receive dispute<br/>Chat, email, app, call transcript"] --> B["Verify identity<br/>Customer or third-party authority"]
    B --> C{"Safe for the agent?"}
    C -- yes --> D["Gather evidence<br/>Bills, reads, tariffs, payments"]
    C -- no --> H["Hand off to a person"]
    D --> E["Calculate and cite policy<br/>Every figure carries a calc_ref"]
    E --> F{"Verifier passes?"}
    F -- yes --> G["Route by approval tier<br/>Tier 1 acts; tier 2-3 need approval"]
    F -- no --> H
    G --> N["Notify customer<br/>Approved template, person signs off"]
    N --> R["Resolved"]
```

*Figure 2: Dispute flow, 10 steps and 2 decisions. Each step is a node in the LangGraph graph. Only tier-1 fixes skip a person. Sensitive cases leave the flow at the first check, and a failed verifier check sends the case to a person too.*

A case also lands with a person when policy is missing or conflicting, the customer asks for a person, or the case has looped back more than twice.

## 14. Case management in DisputeDesk (custom CRM)

Salesforce is not used. Every dispute is a case in **DisputeDesk**, a custom case-management application we build. The agent reads and updates cases only through the CRM connector, and people work the same cases in the DisputeDesk screens. A clickable prototype is in [prototype/crm/](../prototype/crm/index.html); open the file in a browser (synthetic data, simulated agent, no server needed).

### Why a custom application

- The agent, the approval rules and the case record are tightly linked (approval tiers, proposal hash, complaint clock). Owning the application lets those rules live in one place and in our own Python code.
- No licence, org-expiry or third-party AI-feature limits. Nothing in the design depends on a CRM vendor.
- Trade-off: we now build and run the application, including sign-in, access control, backups and accessibility. Section 11 records this as a risk.
- Proposed stack, to confirm in the LLD: Python throughout the back end (FastAPI, Pydantic, SQLAlchemy), PostgreSQL (the same database family as the LangGraph checkpointer, kept in a separate schema), and a plain TypeScript front end built with Vite (no UI framework).

### Objects and fields

| Object | Purpose | Key fields |
| --- | --- | --- |
| Case | One record per dispute, from any channel | Dispute Type, Disputed Amount, Disputed Period Start / End, Complaint Start Date, Vulnerability Flag, Status, Hand-off Reason, Channel, Owner or Queue |
| Dispute Proposal (child of Case) | The agent's proposed fix | Action Type, Amount, calc_ref, Policy Rule IDs, Approval Tier, Proposal Hash, Verifier Result, Approval Status, Approved By |
| Dispute Evidence (child of Case) | What the agent gathered | Evidence Type (bill, read, payment, tariff), Source System, Period, Reference, Summary |
| Case Note | A plain-English note from the agent or a person at each step | Author, Time, Text |
| Audit Entry | Append-only, hash-chained record of every change | Time, Case, Actor, Action, Detail, Previous Hash, Hash |
| User and Role | People who work cases | Name, Role (Advisor, Team Leader, Manager, Complaints Specialist, Vulnerable Customer Team), Approval Limit (advisor tier 1, team leader tier 2, manager tier 3) |

### Case status lifecycle

1. New: created from chat, email, app or call transcript.
2. Verified: identity or third-party authority confirmed.
3. Evidence Gathered.
4. Proposed: Dispute Proposal created and passed by the verifier.
5. Awaiting Approval: tier 2 or 3 only.
6. Approved.
7. Customer Notified.
8. Resolved.

Any stage can move to **Handed Off**, with a queue assigned and a summary added. The application enforces the order of stages; for example, a case cannot reach Approved without an approved proposal.

### What replaces each Salesforce feature

| Need | DisputeDesk design | Requirement |
| --- | --- | --- |
| One case from any channel | Intake endpoints for email, web and in-app chat, and call transcripts, all creating the same Case | FR-01 |
| Complaint clock | A scheduled job computes days since Complaint Start Date; week-6 warning and 8-week breach raise alerts and flag the case | FR-03 |
| Hand-offs | Queues: Vulnerable Customers, Complaints Specialists, Team Leader Approvals | FR-04 |
| Approval tiers | Approval engine in the application: tier set from the proposal using the configured limits; tier 2 needs a team leader and tier 3 a manager | FR-10 |
| Approval tied to the proposal | The server recalculates the SHA-256 hash of the canonical proposal on every change and recalls any approval that no longer matches | FR-10 |
| Reviewer screen | Case page showing evidence, calculation, cited policy, proposal, draft message and the approve, do-not-approve and hand-off buttons | FR-14 |
| Audit | Append-only, hash-chained Audit Entry table, alongside the external immutable log | FR-15 |
| Separation of duties | The agent's service account has no approve, reject or send-final-response permission; those actions need a signed-in person with enough approval limit | FR-10, FR-13 |

### CRM connector (MCP) actions

The connector actions are unchanged; only what sits behind them changes.

| Action | What it does | Access |
| --- | --- | --- |
| create_case | Opens a Billing Dispute case | Create |
| get_case | Reads the case, its evidence and proposals | Read |
| update_status | Moves the case to the next stage | Edit Status only |
| add_note | Adds an agent note to the case | Create |
| submit_proposal | Creates a Dispute Proposal and submits it for approval | Create |
| get_approval_status | Reads the approval outcome | Read |
| route_to_queue | Hands the case to a named queue with a summary | Edit Owner only |

The connector calls the DisputeDesk API with a dedicated service account and a narrow scope limited to these actions. The API refuses anything else, so the limit holds even if the connector is misused.

### Clickable prototype

The prototype shows the intended screens and rules with synthetic data. Use the role switcher in the top bar to see what each person can do.

- Case list with status, approval tier and an 8-week complaint clock.
- Case page with the status stepper and tabs for overview, evidence, calculation, proposal and feed.
- A simulated agent step that moves a case forward: tier 1 is applied by the agent alone, tier 2 and 3 wait for a person, and a vulnerable customer is handed off.
- Approve, do not approve, hand off, take case, edit proposal, and send the final response (people only).
- Editing a proposal changes its hash and recalls the approval.
- Approvals queue, dashboard and a hash-chained audit log.

It runs entirely in the browser and keeps its data in local browser storage. It is a design aid, not the application. Back-billing reductions have no tier-2 band: up to the limit they are tier 1, above it tier 3 (manager). Refunds over the tier-1 limit are tier 2 (team leader) with no upper cap. Rejections are always tier 2 or higher.

### Build steps

- [ ] Agree the proposed stack and hosting (UK or EU region)
- [ ] Confirm sign-in: single sign-on, roles and approval limits
- [ ] Design the database schema, including the audit table
- [ ] Build the API and the seven connector actions with the service account
- [ ] Build the case list, case page, approvals and queue screens from the prototype
- [ ] Add the complaint-clock job and alerts
- [ ] Add the approval engine and hash check on the server
- [ ] Load synthetic customers and disputes
- [ ] Run an accessibility check and a security review

### Limits and risks

| Limit | Workaround |
| --- | --- |
| We own build, run, backup and security of the application | Keep scope to the seven actions and the screens in the prototype; reuse standard sign-in and managed Postgres |
| No built-in email-to-case or chat channels | Build thin intake endpoints; start with web and email, add call transcripts through the API |
| The prototype does not enforce rules on a server | Rules are duplicated in the API in the build; the prototype is for design review only |
| Personal data in the application | Synthetic data only until Anthropic and hosting terms are confirmed (section 11); UK or EU storage |

If the client already has a production CRM, the connector can point at that instead; only the connector and the data mapping change.

## 15. Glossary

| Term | Meaning |
| --- | --- |
| AI agent | Software that reads a request, decides which steps to take, uses tools and prepares an answer |
| MCP (Model Context Protocol) | A standard way to give the AI safe, named actions in other systems |
| RAG (retrieval-augmented generation) | The AI looks up trusted documents first and answers from them, with citations |
| Guardrail | An automatic check that blocks or escalates unsafe input, actions or output |
| Human-in-the-loop | A person reviews and approves certain decisions before they happen |
| calc_ref | The reference number of a calculation made by the calculation service |
| Proposal hash | A fingerprint of a proposal; an approval only counts for that exact version |
| Shadow mode | The agent runs alongside people without affecting customers |
| Back-billing rule | Suppliers cannot bill for energy used more than 12 months ago if the delay was their fault |
| Anthropic API | The hosted service that runs the Claude language models used by the agent |
| Render | The cloud platform that hosts the services and database for the demo |
| LangGraph | A framework that runs a case as a graph of steps with saved state, so it can pause for a person and resume |
| LangChain | A toolkit for connecting AI models, structured outputs, prompts and tools |
| DisputeDesk | The custom case-management application where people and the agent work disputes; replaces Salesforce |
| Deadlock letter | A final response telling the customer they can take the complaint to the Energy Ombudsman |

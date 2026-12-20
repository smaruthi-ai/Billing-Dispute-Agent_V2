# PRD: Billing Dispute Agent

| | |
| --- | --- |
| **Status** | Draft v0.3 for review |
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
14. [Case management in Salesforce (Developer Edition)](#14-case-management-in-salesforce-developer-edition)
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
| Technology | TypeScript, running outside Salesforce; Groq-hosted LLMs; Salesforce Agentforce is not used |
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
- **LangChain building blocks:** model adapters (the project uses Groq-hosted models, and providers can still be swapped), structured output (a proposal must match its schema), prompt templates and MCP tool adapters for the connectors.
- **Audit and control:** every step is audited and passes the guardrails and kill switches.
- **Trace data stays in our control:** hosted tracing services are not used until Compliance approves them.
- **Versions are pinned,** and each framework upgrade is tested against the evaluation set before release.

### Policy lookup (RAG)

The agent never answers policy from memory. It searches an approved library, selects the version in force on the case date, and cites the policy ID, version and exact passage. If no current policy is found, or two conflict, it hands off. Only Compliance can publish to the library, and the verifier checks each citation supports the proposal.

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

## 11. Risks, assumptions and open questions

| Risk | Mitigation |
| --- | --- |
| The agent misses a vulnerable customer | First-turn detector, low hand-off threshold, any later signal also hands off, sample reviews |
| Wrong amounts are shown or refunded | Only the calculation service produces figures; output check matches every figure to calc_ref |
| Out-of-date policy is used | Date-aware search, policy versioning, Compliance-only publishing |
| Over-reliance on auto-approval | Small tier-1 limits, gradual rollout, reversal-rate monitoring |
| Customer text manipulates the AI | Injection filter, tool allow-lists, limits enforced in code |
| The model provider (Groq) processes or keeps case data outside agreed regions or terms | Confirm region, data processing agreement and retention before real data is sent; mask data before every call; synthetic data only until confirmed; hand off if the provider is unavailable |
| Poor data in source systems | Missing or conflicting data triggers hand-off rather than a guess |

### Assumptions

- Source systems expose the data the connectors need through stable interfaces.
- A calculation service exists, or is built, that can apply tariffs and the back-billing limit deterministically.
- Compliance will own and maintain the policy library.

### Open questions

- [ ] Which dispute types go live first in limited auto mode?
- [ ] Are the starting approval thresholds signed off by Finance and Compliance?
- [ ] Which CRM will production use?
- [ ] What is the agreed definition of micro-business for scope checks?
- [ ] How long must audit records and transcripts be kept?
- [ ] Can Groq meet our UK or EU residency, data processing agreement, retention and no-training requirements? Until confirmed, only synthetic data is used.
- [ ] Which embedding model and re-ranker will policy search use, if Groq does not offer them?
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

## 14. Case management in Salesforce (Developer Edition)

Salesforce holds every dispute as a Case, and the agent reads and updates it only through the CRM connector. For the build and demo we use a free Salesforce Developer Edition org. Production CRM is an open question (section 11).

### Why Developer Edition

- It is a free, full-featured version of Enterprise Edition. Agentforce and Data Cloud come with it but are not used in this project.
- It is not a 30-day trial; the org stays as long as it is used (see limits below).
- The agent runs outside Salesforce (TypeScript, LangGraph and MCP). Salesforce is the system of record for the case only; Salesforce Agentforce is not used.

### Objects and fields

| Object | Purpose | Key fields |
| --- | --- | --- |
| Case (record type Billing Dispute) | One record per dispute, from any channel | Dispute Type, Disputed Amount, Disputed Period Start / End, Complaint Start Date, Vulnerability Flag, Agent Status, Hand-off Reason, Channel |
| Dispute Proposal (custom, child of Case) | The agent's proposed fix | Action Type, Amount, calc_ref, Policy Rule IDs, Approval Tier, Proposal Hash, Verifier Result, Status |
| Dispute Evidence (custom, child of Case) | What the agent gathered | Evidence Type (bill, read, payment, tariff), Source System, Period, Reference, Summary |
| Case Feed | A plain-English note from the agent at each step | n/a |

### Case status lifecycle

1. New: created from chat, email, app or call transcript.
2. Verified: identity or third-party authority confirmed.
3. Evidence Gathered.
4. Proposed: Dispute Proposal created and passed by the verifier.
5. Awaiting Approval: tier 2 or 3 only.
6. Approved.
7. Customer Notified.
8. Resolved.

Any stage can move to **Handed Off**, with a queue assigned and a summary added. Validation rules stop stages being skipped; for example, a case cannot reach Approved without an approved proposal.

### Salesforce features used

| Need | Salesforce feature | Requirement |
| --- | --- | --- |
| One case from any channel | Email-to-Case and Messaging for web and in-app chat; call transcripts loaded through the API | FR-01 |
| Complaint clock | Entitlements and Milestones: 8-week milestone with a week-6 warning | FR-03 |
| Hand-offs | Queues: Vulnerable Customers, Complaints Specialists, Team Leader Approvals | FR-04 |
| Approval tiers | Approval process on Dispute Proposal, with entry criteria by tier | FR-10 |
| Approval tied to the proposal | Apex trigger recalculates the hash on any change and recalls an approval that no longer matches | FR-10 |
| Reviewer screen | Lightning record page with an LWC showing evidence, calculation, cited policy and draft message | FR-14 |
| Audit | Field History Tracking, alongside the external append-only log | FR-15 |

### CRM connector (MCP) actions

| Action | What it does | Access |
| --- | --- | --- |
| create_case | Opens a Billing Dispute case | Create |
| get_case | Reads the case, its evidence and proposals | Read |
| update_status | Moves the case to the next stage | Edit Status only |
| add_note | Adds an agent note to the Case Feed | Create |
| submit_proposal | Creates a Dispute Proposal and submits it for approval | Create |
| get_approval_status | Reads the approval outcome | Read |
| route_to_queue | Hands the case to a named queue with a summary | Edit Owner only |

The connector signs in as an integration user through a connected app, with a permission set limited to these objects and fields. It cannot approve, delete or change approval records. Salesforce also offers hosted MCP for Developer Edition that follows object and field-level security; check it against the narrow action list above before using it.

### Setup steps

- [ ] Sign up for a Developer Edition (not the 30-day trial) at developer.salesforce.com
- [ ] Create the Billing Dispute record type, page layout and Status values
- [ ] Create the Dispute Proposal and Dispute Evidence objects and fields
- [ ] Set up Entitlements and Milestones for the 8-week complaint clock
- [ ] Create the queues and the approval process
- [ ] Create the connected app, integration user and permission set
- [ ] Build the reviewer LWC and Lightning page
- [ ] Load synthetic customers and disputes
- [ ] Keep all metadata in the GitHub repo with Salesforce DX

### Limits and workarounds

| Limit | Workaround |
| --- | --- |
| An org not logged into for 45 days is flagged inactive; logging in within 14 days reactivates it, after that it is permanently deleted | Create a connected app, which exempts the org from expiry, and keep all metadata in source control |
| Free limits suit learning, not production volumes | Demo with a few dozen synthetic disputes |
| Salesforce may limit use of its AI features | Not affected: Agentforce is not used and the agent runs outside Salesforce |
| Service Cloud Voice and Shield are likely not available (to confirm) | Load call transcripts through the API; use Field History Tracking |
| Small data storage | Synthetic data only, kept light |

For production, the same design moves to the client's Service Cloud org; only the connector's login and the data change.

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
| Groq | The hosted service that runs the language models used by the agent |
| LangGraph | A framework that runs a case as a graph of steps with saved state, so it can pause for a person and resume |
| LangChain | A toolkit for connecting AI models, structured outputs, prompts and tools |
| Deadlock letter | A final response telling the customer they can take the complaint to the Energy Ombudsman |

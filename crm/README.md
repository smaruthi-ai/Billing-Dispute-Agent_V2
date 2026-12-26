# crm

The DisputeDesk API is in `../src/disputedesk` (FastAPI, SQLAlchemy, PostgreSQL). It uses the rules in `../src/dispute_core`.

## Run locally

```bash
docker compose up -d                              # PostgreSQL on 127.0.0.1:5432
python3 scripts/make_dev_tokens.py                # copy the DISPUTEDESK_TOKENS line into your .env
set -a; source .env; set +a
uv run uvicorn disputedesk.main:app_factory --factory --reload
# API docs at http://127.0.0.1:8000/docs
```

`/api/agent/*` is the CRM connector (the seven actions) and accepts only the agent's token. Everything else is for signed-in people. See LLD section 8.6.

## Tests

```bash
uv run pytest tests/api                           # in-memory SQLite, fast
TEST_DATABASE_URL=postgresql+psycopg://... uv run pytest tests/api   # against a real PostgreSQL
```

## Database migrations

Tables on PostgreSQL are built by Alembic, not at start-up (SQLite for local tests still builds itself).

```bash
set -a; source .env; set +a
uv run alembic upgrade head                       # create or update the tables and the audit-log triggers
uv run alembic revision --autogenerate -m "what changed"   # after editing src/disputedesk/db.py; review the file it writes
uv run alembic check                              # fails if the models and the migrations disagree
```

## Deploy to Render

`render.yaml` is a blueprint for the API and a PostgreSQL database in Frankfurt. You do these steps in your own Render account:

1. In Render: **New → Blueprint**, connect the `Billing-Dispute-Agent_V2` repository, and apply `render.yaml`.
2. When asked for `DISPUTEDESK_TOKENS`, run `python3 scripts/make_dev_tokens.py` and paste the JSON value it prints. Keep the per-user tokens it prints somewhere private; they are not stored anywhere else.
3. Wait for the deploy; the start command runs `alembic upgrade head` first (the free plan has no pre-deploy step). Then open `https://<service>.onrender.com/health`.
4. Use synthetic data only until UK/EU data handling is confirmed with Render and Anthropic.

The free plan sleeps when idle and the free database expires after 30 days; both are fine for a demo.

## Deploy the agent service to Render

The same blueprint also creates `disputedesk-agent`. After the API is live:

1. In Render, open `disputedesk-agent` → **Environment** and fill in:
   - `DISPUTEDESK_API_URL`: the API's URL, for example `https://disputedesk-api.onrender.com` (no trailing slash).
   - `DISPUTEDESK_AGENT_TOKEN`: the `agent-svc` token from `make_dev_tokens.py` (the key whose user is `agent-svc` in the API's `DISPUTEDESK_TOKENS`).
   - `AGENT_INBOUND_TOKEN`: a new random secret of at least 16 characters, for example `python3 -c "import secrets;print(secrets.token_urlsafe(32))"`. Callers send it as a Bearer token.
2. Leave `AGENT_MODEL=stub` and `ANTHROPIC_API_KEY` empty first. Stub is free.
3. Test: `curl -X POST https://<agent>.onrender.com/messages -H "Authorization: Bearer <AGENT_INBOUND_TOKEN>" -H "content-type: application/json" -d '{"message_id":"T1","customer_ref":"CUST-1001","text":"billed on an estimate, my meter read is lower"}'`
4. To use Claude: set a spend limit in the Anthropic Console, add `ANTHROPIC_API_KEY` as a secret in Render, and change `AGENT_MODEL` to `claude`.

## Docker

One `Dockerfile` builds an image used by both services (the API by default; set `SERVICE=agent` for the agent).

```bash
docker compose up -d postgres                 # database only
docker compose --profile app up --build      # database + API (127.0.0.1:8000) + agent (127.0.0.1:8001)
```

Put `DISPUTEDESK_TOKENS`, `DISPUTEDESK_AGENT_TOKEN` (the `agent-svc` token) and `AGENT_INBOUND_TOKEN` in your git-ignored `.env` first; compose stops with a clear message if one is missing. The image contains no secrets.

### Render with Docker

Create each service with **Runtime: Docker** (same repo, same `Dockerfile`):
- `disputedesk-api`: environment `DATABASE_URL` (the database's **Internal Database URL**) and `DISPUTEDESK_TOKENS`.
- `disputedesk-agent`: environment `SERVICE=agent`, `DISPUTEDESK_API_URL`, `DISPUTEDESK_AGENT_TOKEN`, `AGENT_INBOUND_TOKEN`. Leave Docker Command empty.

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

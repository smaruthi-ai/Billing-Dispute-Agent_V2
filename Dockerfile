# One image for both services. Which one runs is chosen by the start command:
#   API    (default): migrates the database, then serves DisputeDesk
#   agent: set the environment variable SERVICE=agent (no command override needed)
# No secrets are baked in: DATABASE_URL, tokens and the Anthropic key arrive as environment variables.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY pyproject.toml ./
COPY src ./src
COPY config ./config
COPY alembic.ini ./
COPY alembic ./alembic
# Editable, because the rules file config/limits.yaml is read from the checkout next to src/.
RUN pip install -e ".[agent]"

RUN useradd --create-home --uid 10001 app && chown -R app /app
USER app

EXPOSE 8000
# SERVICE picks what runs: unset or "api" = migrate then serve DisputeDesk; "agent" = the agent service.
CMD ["sh", "-c", "if [ \"$SERVICE\" = agent ]; then exec uvicorn dispute_agent.service:app_factory --factory --host 0.0.0.0 --port ${PORT:-8000}; else alembic upgrade head && exec uvicorn disputedesk.main:app_factory --factory --host 0.0.0.0 --port ${PORT:-8000}; fi"]

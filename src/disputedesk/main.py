"""Application factory. Run locally:
    DISPUTEDESK_TOKENS='{...}' DATABASE_URL=postgresql+psycopg://... uv run uvicorn disputedesk.main:app
"""
from __future__ import annotations

import os
from datetime import date

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from dispute_core.config import Config, load_config

from .api import agent, health, people
from .auth import Principal, load_tokens
from .db import init_db, make_engine, make_sessionmaker
from .errors import ApiError


def create_app(database_url: str | None = None, tokens: dict[str, Principal] | None = None,
               cfg: Config | None = None, today=date.today) -> FastAPI:
    app = FastAPI(title="DisputeDesk API", version="0.1.0")
    engine = make_engine(database_url or os.environ.get("DATABASE_URL", "sqlite:///./disputedesk.db"))
    # Local SQLite builds its own tables. Any other database must already be migrated
    # (`alembic upgrade head`) unless DISPUTEDESK_INIT_DB=1 is set for a throwaway database.
    if engine.dialect.name == "sqlite" or os.environ.get("DISPUTEDESK_INIT_DB") == "1":
        init_db(engine)
    app.state.engine = engine
    app.state.sessionmaker = make_sessionmaker(engine)
    app.state.tokens = tokens if tokens is not None else load_tokens()
    app.state.cfg = cfg or load_config()
    app.state.today = today

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status, content={"error": {"code": exc.code, "message": exc.message}})

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        detail = "; ".join(f"{'.'.join(str(x) for x in e['loc'][1:])}: {e['msg']}" for e in exc.errors())
        return JSONResponse(status_code=422, content={"error": {"code": "INVALID_INPUT", "message": detail}})

    app.include_router(health)
    app.include_router(agent)
    app.include_router(people)
    return app


def app_factory() -> FastAPI:  # uvicorn --factory disputedesk.main:app_factory
    return create_app()

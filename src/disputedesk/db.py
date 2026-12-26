"""Database models. Works on PostgreSQL (target) and SQLite (fast tests).

The audit table is insert-only: the ORM refuses updates and deletes, and a database trigger
refuses them too, so even a direct SQL change fails. In production the application role also
has INSERT and SELECT only on this table.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import (JSON, BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Index, Integer,
                        String, Text, UniqueConstraint, create_engine, event, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

Json = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    pass


class Case(Base):
    __tablename__ = "case_"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_message_id: Mapped[str | None] = mapped_column(String(200), unique=True)
    customer_ref: Mapped[str] = mapped_column(String(100))
    customer_name: Mapped[str] = mapped_column(String(200), default="")
    dispute_type: Mapped[str] = mapped_column(String(50))
    channel: Mapped[str] = mapped_column(String(30))
    disputed_amount_pence: Mapped[int] = mapped_column(BigInteger, default=0)
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    complaint_start_date: Mapped[date] = mapped_column(Date)
    vulnerability_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(30), default="New")
    handoff_reason: Mapped[str | None] = mapped_column(Text)
    handoff_summary: Mapped[str | None] = mapped_column(Text)
    queue: Mapped[str | None] = mapped_column(String(50))
    owner: Mapped[str | None] = mapped_column(String(100))
    signed_off_by: Mapped[str | None] = mapped_column(String(100))
    signed_off_at: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[str] = mapped_column(String(40))
    proposals: Mapped[list["Proposal"]] = relationship(back_populates="case", order_by="(Proposal.version, Proposal.created_at)")
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="case")
    notes: Mapped[list["Note"]] = relationship(back_populates="case", order_by="Note.id")

    @property
    def ref(self) -> str:
        return f"DC-{self.id:04d}"

    __table_args__ = (CheckConstraint("disputed_amount_pence >= 0"),)


class Proposal(Base):
    __tablename__ = "dispute_proposal"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("case_.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20))  # Submitted | Approved | Rejected | Superseded
    action_type: Mapped[str] = mapped_column(String(40))
    amount_pence: Mapped[int] = mapped_column(BigInteger)
    body: Mapped[dict] = mapped_column(Json)  # the full structured proposal
    proposal_hash: Mapped[str] = mapped_column(String(64))
    tier: Mapped[int] = mapped_column(Integer)  # computed by code
    auto_eligible: Mapped[bool] = mapped_column(Boolean, default=False)  # tier 1, auto-action on for this type, not person-edited
    verifier_result: Mapped[str] = mapped_column(String(20))
    has_exception: Mapped[bool] = mapped_column(Boolean, default=False)
    reversible: Mapped[bool] = mapped_column(Boolean, default=True)
    edited_by: Mapped[str | None] = mapped_column(String(100))
    approval_mode: Mapped[str | None] = mapped_column(String(10))  # auto | person
    approved_by: Mapped[str | None] = mapped_column(String(100))
    approved_hash: Mapped[str | None] = mapped_column(String(64))
    decided_at: Mapped[str | None] = mapped_column(String(40))
    decision_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(40))
    case: Mapped[Case] = relationship(back_populates="proposals")
    __table_args__ = (CheckConstraint("amount_pence >= 0"), UniqueConstraint("case_id", "version", "id"))


class Evidence(Base):
    __tablename__ = "dispute_evidence"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("case_.id"), index=True)
    evidence_type: Mapped[str] = mapped_column(String(30))
    source_system: Mapped[str] = mapped_column(String(50))
    period: Mapped[str] = mapped_column(String(60), default="")
    reference: Mapped[str] = mapped_column(String(100))
    summary: Mapped[str] = mapped_column(Text)
    case: Mapped[Case] = relationship(back_populates="evidence")


class Note(Base):
    __tablename__ = "case_note"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("case_.id"), index=True)
    author_kind: Mapped[str] = mapped_column(String(10))  # agent | person | system
    author: Mapped[str] = mapped_column(String(100))
    text: Mapped[str] = mapped_column(Text)
    ts: Mapped[str] = mapped_column(String(40))
    case: Mapped[Case] = relationship(back_populates="notes")


class AuditEntry(Base):
    __tablename__ = "audit_event"
    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(40), unique=True)
    ts: Mapped[str] = mapped_column(String(40))
    case_id: Mapped[str] = mapped_column(String(20), index=True)
    actor_type: Mapped[str] = mapped_column(String(10))
    actor_id: Mapped[str] = mapped_column(String(100))
    event_type: Mapped[str] = mapped_column(String(30))
    payload: Mapped[dict] = mapped_column(Json)
    payload_hash: Mapped[str] = mapped_column(String(64))
    prev_hash: Mapped[str] = mapped_column(String(64))
    chain_hash: Mapped[str] = mapped_column(String(64))
    # One successor per event: two writers cannot fork a case's chain.
    __table_args__ = (Index("uq_audit_chain", "case_id", "prev_hash", unique=True),)


@event.listens_for(AuditEntry, "before_update")
@event.listens_for(AuditEntry, "before_delete")
def _audit_is_insert_only(mapper, connection, target):  # noqa: ARG001
    raise RuntimeError("audit_event is insert-only")


_TRIGGERS = {
    "postgresql": [
        """CREATE OR REPLACE FUNCTION audit_event_immutable() RETURNS trigger AS $$
           BEGIN RAISE EXCEPTION 'audit_event is insert-only'; END; $$ LANGUAGE plpgsql""",
        "DROP TRIGGER IF EXISTS audit_event_no_change ON audit_event",
        """CREATE TRIGGER audit_event_no_change BEFORE UPDATE OR DELETE ON audit_event
           FOR EACH ROW EXECUTE FUNCTION audit_event_immutable()""",
    ],
    "sqlite": [
        "DROP TRIGGER IF EXISTS audit_event_no_update",
        "DROP TRIGGER IF EXISTS audit_event_no_delete",
        "CREATE TRIGGER audit_event_no_update BEFORE UPDATE ON audit_event BEGIN SELECT RAISE(ABORT, 'audit_event is insert-only'); END",
        "CREATE TRIGGER audit_event_no_delete BEFORE DELETE ON audit_event BEGIN SELECT RAISE(ABORT, 'audit_event is insert-only'); END",
    ],
}


def normalise_url(url: str) -> str:
    """Render and other hosts hand out postgres:// or postgresql:// URLs; use the psycopg 3 driver."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def make_engine(url: str) -> Engine:
    url = normalise_url(url)
    kwargs = {}
    if url.startswith("sqlite"):
        from sqlalchemy.pool import StaticPool
        kwargs = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url or url == "sqlite://":
            kwargs["poolclass"] = StaticPool
    return create_engine(url, **kwargs)


def audit_trigger_sql(dialect: str) -> list[str]:
    return list(_TRIGGERS.get(dialect, []))


def init_db(engine: Engine) -> None:
    """Create tables and the audit triggers directly. For local SQLite and tests only:
    PostgreSQL environments are built by `alembic upgrade head`."""
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        for stmt in audit_trigger_sql(engine.dialect.name):
            conn.execute(text(stmt))


def make_sessionmaker(engine: Engine) -> sessionmaker:
    return sessionmaker(engine, expire_on_commit=False)

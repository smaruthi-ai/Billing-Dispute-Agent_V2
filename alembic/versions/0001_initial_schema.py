"""initial schema

Revision ID: 0001
Revises: 
Create Date: 2026-12-26 10:45:21.962205
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from disputedesk.db import audit_trigger_sql

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('audit_event',
    sa.Column('seq', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('event_id', sa.String(length=40), nullable=False),
    sa.Column('ts', sa.String(length=40), nullable=False),
    sa.Column('case_id', sa.String(length=20), nullable=False),
    sa.Column('actor_type', sa.String(length=10), nullable=False),
    sa.Column('actor_id', sa.String(length=100), nullable=False),
    sa.Column('event_type', sa.String(length=30), nullable=False),
    sa.Column('payload', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('payload_hash', sa.String(length=64), nullable=False),
    sa.Column('prev_hash', sa.String(length=64), nullable=False),
    sa.Column('chain_hash', sa.String(length=64), nullable=False),
    sa.PrimaryKeyConstraint('seq'),
    sa.UniqueConstraint('event_id')
    )
    op.create_index(op.f('ix_audit_event_case_id'), 'audit_event', ['case_id'], unique=False)
    op.create_index('uq_audit_chain', 'audit_event', ['case_id', 'prev_hash'], unique=True)
    op.create_table('case_',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('source_message_id', sa.String(length=200), nullable=True),
    sa.Column('customer_ref', sa.String(length=100), nullable=False),
    sa.Column('customer_name', sa.String(length=200), nullable=False),
    sa.Column('dispute_type', sa.String(length=50), nullable=False),
    sa.Column('channel', sa.String(length=30), nullable=False),
    sa.Column('disputed_amount_pence', sa.BigInteger(), nullable=False),
    sa.Column('period_start', sa.Date(), nullable=True),
    sa.Column('period_end', sa.Date(), nullable=True),
    sa.Column('complaint_start_date', sa.Date(), nullable=False),
    sa.Column('vulnerability_flag', sa.Boolean(), nullable=False),
    sa.Column('status', sa.String(length=30), nullable=False),
    sa.Column('handoff_reason', sa.Text(), nullable=True),
    sa.Column('handoff_summary', sa.Text(), nullable=True),
    sa.Column('queue', sa.String(length=50), nullable=True),
    sa.Column('owner', sa.String(length=100), nullable=True),
    sa.Column('signed_off_by', sa.String(length=100), nullable=True),
    sa.Column('signed_off_at', sa.String(length=40), nullable=True),
    sa.Column('created_at', sa.String(length=40), nullable=False),
    sa.CheckConstraint('disputed_amount_pence >= 0'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('source_message_id')
    )
    op.create_table('case_note',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('case_id', sa.Integer(), nullable=False),
    sa.Column('author_kind', sa.String(length=10), nullable=False),
    sa.Column('author', sa.String(length=100), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('ts', sa.String(length=40), nullable=False),
    sa.ForeignKeyConstraint(['case_id'], ['case_.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_case_note_case_id'), 'case_note', ['case_id'], unique=False)
    op.create_table('dispute_evidence',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('case_id', sa.Integer(), nullable=False),
    sa.Column('evidence_type', sa.String(length=30), nullable=False),
    sa.Column('source_system', sa.String(length=50), nullable=False),
    sa.Column('period', sa.String(length=60), nullable=False),
    sa.Column('reference', sa.String(length=100), nullable=False),
    sa.Column('summary', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['case_id'], ['case_.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_dispute_evidence_case_id'), 'dispute_evidence', ['case_id'], unique=False)
    op.create_table('dispute_proposal',
    sa.Column('id', sa.String(length=100), nullable=False),
    sa.Column('case_id', sa.Integer(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('action_type', sa.String(length=40), nullable=False),
    sa.Column('amount_pence', sa.BigInteger(), nullable=False),
    sa.Column('body', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('proposal_hash', sa.String(length=64), nullable=False),
    sa.Column('tier', sa.Integer(), nullable=False),
    sa.Column('auto_eligible', sa.Boolean(), nullable=False),
    sa.Column('verifier_result', sa.String(length=20), nullable=False),
    sa.Column('has_exception', sa.Boolean(), nullable=False),
    sa.Column('reversible', sa.Boolean(), nullable=False),
    sa.Column('edited_by', sa.String(length=100), nullable=True),
    sa.Column('approval_mode', sa.String(length=10), nullable=True),
    sa.Column('approved_by', sa.String(length=100), nullable=True),
    sa.Column('approved_hash', sa.String(length=64), nullable=True),
    sa.Column('decided_at', sa.String(length=40), nullable=True),
    sa.Column('decision_reason', sa.Text(), nullable=True),
    sa.Column('created_at', sa.String(length=40), nullable=False),
    sa.CheckConstraint('amount_pence >= 0'),
    sa.ForeignKeyConstraint(['case_id'], ['case_.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('case_id', 'version', 'id')
    )
    op.create_index(op.f('ix_dispute_proposal_case_id'), 'dispute_proposal', ['case_id'], unique=False)
    # The audit log is insert-only: reject UPDATE and DELETE in the database itself.
    for stmt in audit_trigger_sql(op.get_bind().dialect.name):
        op.execute(stmt)


def downgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == 'postgresql':
        op.execute('DROP TRIGGER IF EXISTS audit_event_no_change ON audit_event')
        op.execute('DROP FUNCTION IF EXISTS audit_event_immutable()')
    elif dialect == 'sqlite':
        op.execute('DROP TRIGGER IF EXISTS audit_event_no_update')
        op.execute('DROP TRIGGER IF EXISTS audit_event_no_delete')
    op.drop_index(op.f('ix_dispute_proposal_case_id'), table_name='dispute_proposal')
    op.drop_table('dispute_proposal')
    op.drop_index(op.f('ix_dispute_evidence_case_id'), table_name='dispute_evidence')
    op.drop_table('dispute_evidence')
    op.drop_index(op.f('ix_case_note_case_id'), table_name='case_note')
    op.drop_table('case_note')
    op.drop_table('case_')
    op.drop_index('uq_audit_chain', table_name='audit_event')
    op.drop_index(op.f('ix_audit_event_case_id'), table_name='audit_event')
    op.drop_table('audit_event')


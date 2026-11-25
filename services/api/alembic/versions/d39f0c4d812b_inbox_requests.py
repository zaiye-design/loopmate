"""Track V2 capture, extraction attempts and human review separately."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = 'd39f0c4d812b'
down_revision = 'c781f4a2910d'
branch_labels = depends_on = None


def upgrade():
    op.add_column('source_items', sa.Column('source_protocol', sa.Integer(), server_default='1', nullable=False))
    op.execute('UPDATE source_items SET source_protocol=2 WHERE id IN (SELECT source_id FROM inbox_extractions)')
    op.add_column('inbox_v2_items', sa.Column('reviewed_text', sa.Text()))
    op.add_column('inbox_v2_items', sa.Column('clarification', JSONB()))
    op.create_table('inbox_extraction_requests',
        sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('source_id', sa.Uuid(), sa.ForeignKey('source_items.id'), nullable=False),
        sa.Column('request_id', sa.Uuid(), nullable=False),
        sa.Column('attempt', sa.Integer(), nullable=False),
        sa.Column('base_batch_id', sa.Uuid(), sa.ForeignKey('inbox_extractions.id')),
        sa.Column('batch_id', sa.Uuid(), sa.ForeignKey('inbox_extractions.id')),
        sa.Column('status', sa.Text(), nullable=False),
        sa.Column('error', sa.Text()),
        sa.Column('model', sa.Text(), nullable=False),
        sa.Column('created_by', sa.Uuid(), sa.ForeignKey('profiles.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('source_id', 'request_id'), sa.UniqueConstraint('source_id', 'attempt'),
        sa.CheckConstraint("status IN ('processing','completed','failed')"))


def downgrade():
    op.drop_table('inbox_extraction_requests')
    op.drop_column('inbox_v2_items', 'clarification')
    op.drop_column('inbox_v2_items', 'reviewed_text')
    op.drop_column('source_items', 'source_protocol')

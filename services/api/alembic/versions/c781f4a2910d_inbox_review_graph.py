"""Store V2 batches and review decisions alongside V1 candidates."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = 'c781f4a2910d'
down_revision = '9d5f31a4c2eb'
branch_labels = None
depends_on = None


def review_columns():
    return (
        sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('batch_id', sa.Uuid(), sa.ForeignKey('inbox_extractions.id'), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('evidence', JSONB(), nullable=False),
        sa.Column('state', sa.Text(), nullable=False, server_default='pending'),
        sa.Column('reviewed_by', sa.Uuid(), sa.ForeignKey('profiles.id')),
        sa.Column('reviewed_at', sa.DateTime(timezone=True)),
        sa.UniqueConstraint('batch_id', 'position'),
        sa.CheckConstraint("state IN ('pending','accepted','rejected')"),
        sa.CheckConstraint("(state = 'pending') = (reviewed_at IS NULL) AND "
                           "(state = 'pending') = (reviewed_by IS NULL)"),
    )


def upgrade():
    op.create_table('inbox_extractions',
        sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('source_id', sa.Uuid(), sa.ForeignKey('source_items.id'), nullable=False),
        sa.Column('generation', sa.Integer(), nullable=False),
        sa.Column('raw_text', sa.Text(), nullable=False),
        sa.Column('created_by', sa.Uuid(), sa.ForeignKey('profiles.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('source_id', 'generation'), sa.CheckConstraint('generation > 0'))
    op.create_table('inbox_v2_items', *review_columns(),
        sa.Column('local_id', sa.Text(), nullable=False),
        sa.Column('kind', sa.Text(), nullable=False),
        sa.Column('proposal', JSONB(), nullable=False),
        sa.Column('task_id', sa.Uuid(), sa.ForeignKey('tasks.id', ondelete='SET NULL'), unique=True),
        sa.Column('confirmation', JSONB()),
        sa.UniqueConstraint('batch_id', 'id'), sa.UniqueConstraint('batch_id', 'local_id'),
        sa.CheckConstraint("kind IN ('task','background','date','constraint','ambiguity')"))
    op.create_table('inbox_candidate_links', *review_columns(),
        sa.Column('from_id', sa.Uuid(), nullable=False),
        sa.Column('to_id', sa.Uuid(), nullable=False),
        sa.Column('relation', sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(['batch_id','from_id'], ['inbox_v2_items.batch_id','inbox_v2_items.id']),
        sa.ForeignKeyConstraint(['batch_id','to_id'], ['inbox_v2_items.batch_id','inbox_v2_items.id']),
        sa.UniqueConstraint('batch_id','from_id','to_id','relation'),
        sa.CheckConstraint("relation IN ('applies_to','context_of','questions','qualified_by')"),
        sa.CheckConstraint('from_id <> to_id'))


def downgrade():
    op.drop_table('inbox_candidate_links')
    op.drop_table('inbox_v2_items')
    op.drop_table('inbox_extractions')

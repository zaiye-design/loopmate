"""Store private feedback, reviewed skill evidence and historical role comparisons."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = 'a4d18c930b72'
down_revision = 'd39f0c4d812b'
branch_labels = None
depends_on = None


def record():
    return [
        sa.Column('id', sa.UUID(), primary_key=True),
        sa.Column('workspace_id', sa.UUID(), sa.ForeignKey('workspaces.id'), nullable=False, index=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    ]


def actor():
    return sa.Column('created_by', sa.UUID(), sa.ForeignKey('profiles.id'), nullable=False)


def upgrade():
    op.create_table('growth_feedback', *record(), actor(),
        sa.Column('title', sa.Text(), nullable=False), sa.Column('kind', sa.Text(), nullable=False),
        sa.Column('raw', sa.Text(), nullable=False), sa.Column('analyzed', sa.Boolean(), nullable=False),
        sa.Column('project_id', sa.UUID()), sa.Column('task_id', sa.UUID()),
        sa.UniqueConstraint('id', 'workspace_id'),
        sa.ForeignKeyConstraint(['project_id', 'workspace_id'], ['projects.id', 'projects.workspace_id'],
                                ondelete='SET NULL (project_id)'),
        sa.ForeignKeyConstraint(['task_id', 'workspace_id'], ['tasks.id', 'tasks.workspace_id'],
                                ondelete='SET NULL (task_id)'))
    op.create_table('growth_findings', *record(),
        sa.Column('feedback_id', sa.UUID(), nullable=False), sa.Column('proposal', JSONB(), nullable=False),
        sa.Column('state', sa.Text(), nullable=False), sa.Column('skill_id', sa.UUID()),
        sa.Column('review', JSONB()), sa.Column('reviewed_by', sa.UUID(), sa.ForeignKey('profiles.id')),
        sa.Column('reviewed_at', sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(['feedback_id', 'workspace_id'], ['growth_feedback.id', 'growth_feedback.workspace_id']),
        sa.ForeignKeyConstraint(['skill_id', 'workspace_id'], ['skills.id', 'skills.workspace_id']),
        sa.CheckConstraint("state IN ('pending','accepted','rejected')"))
    op.create_table('growth_gap_reports', *record(), actor(),
        sa.Column('role', sa.Text(), nullable=False), sa.Column('source', sa.Text(), nullable=False),
        sa.Column('mode', sa.Text(), nullable=False), sa.Column('results', JSONB(), nullable=False))


def downgrade():
    op.drop_table('growth_gap_reports')
    op.drop_table('growth_findings')
    op.drop_table('growth_feedback')

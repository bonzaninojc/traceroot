"""Schema inicial imutável. Próximas alterações exigem nova revisão."""
from alembic import op
import sqlalchemy as sa
revision = '0001'
down_revision = None

def upgrade():
    op.create_table('incidents', sa.Column('id', sa.String(32), primary_key=True),
        sa.Column('service', sa.String(32), nullable=False, index=True), sa.Column('state', sa.String(32), nullable=False, index=True),
        sa.Column('title', sa.String(200), nullable=False), sa.Column('created_at', sa.Float, nullable=False),
        sa.Column('updated_at', sa.Float, nullable=False), sa.Column('request', sa.JSON, nullable=False),
        sa.Column('bundle', sa.JSON, nullable=False), sa.Column('report', sa.JSON, nullable=False), sa.Column('usage', sa.JSON, nullable=False),
        sa.Column('postmortem', sa.Text, nullable=False), sa.Column('jira_key', sa.String(100), nullable=True, unique=True), sa.Column('error', sa.Text, nullable=True))
    op.create_table('events', sa.Column('id', sa.Integer, primary_key=True, autoincrement=True),
        sa.Column('incident_id', sa.String(32), sa.ForeignKey('incidents.id'), nullable=False, index=True),
        sa.Column('at', sa.Float, nullable=False), sa.Column('kind', sa.String(64), nullable=False), sa.Column('payload', sa.JSON, nullable=False))
    op.create_table('proposals', sa.Column('id', sa.String(32), primary_key=True),
        sa.Column('incident_id', sa.String(32), sa.ForeignKey('incidents.id'), nullable=False, index=True),
        sa.Column('version', sa.String(64), nullable=False), sa.Column('spec', sa.JSON, nullable=False),
        sa.Column('state', sa.String(32), nullable=False, index=True), sa.Column('created_at', sa.Float, nullable=False),
        sa.Column('expires_at', sa.Float, nullable=False), sa.Column('execution_started', sa.Float, nullable=True),
        sa.Column('observe_until', sa.Float, nullable=True), sa.Column('result', sa.JSON, nullable=False), sa.Column('baseline', sa.JSON, nullable=False))
    op.create_table('jobs', sa.Column('id', sa.String(32), primary_key=True),
        sa.Column('incident_id', sa.String(32), sa.ForeignKey('incidents.id'), nullable=False), sa.Column('mode', sa.String(32), nullable=False),
        sa.Column('state', sa.String(32), nullable=False, index=True), sa.Column('created_at', sa.Float, nullable=False), sa.Column('started_at', sa.Float, nullable=True))
    op.create_table('outbox', sa.Column('id', sa.Integer, primary_key=True, autoincrement=True),
        sa.Column('incident_id', sa.String(32), sa.ForeignKey('incidents.id'), nullable=False), sa.Column('dedupe', sa.String(150), nullable=False, unique=True),
        sa.Column('channel', sa.String(32), nullable=False), sa.Column('state', sa.String(32), nullable=False),
        sa.Column('payload', sa.JSON, nullable=False), sa.Column('attempts', sa.Integer, nullable=False), sa.Column('error', sa.Text, nullable=True), sa.Column('created_at', sa.Float, nullable=False))
    op.create_table('deploys', sa.Column('id', sa.String(32), primary_key=True), sa.Column('service', sa.String(32), nullable=False, index=True),
        sa.Column('version', sa.String(64), nullable=False), sa.Column('summary', sa.String(1000), nullable=False), sa.Column('at', sa.Float, nullable=False))
    op.create_table('settings', sa.Column('key', sa.String(100), primary_key=True), sa.Column('value', sa.JSON, nullable=False))
    op.create_table('preventive_tasks', sa.Column('id', sa.String(32), primary_key=True),
        sa.Column('incident_id', sa.String(32), sa.ForeignKey('incidents.id'), nullable=False), sa.Column('client_id', sa.String(64), nullable=False),
        sa.Column('summary', sa.String(200), nullable=False), sa.Column('description', sa.Text, nullable=False), sa.Column('jira_key', sa.String(100), nullable=True),
        sa.UniqueConstraint('incident_id', 'client_id'))

def downgrade():
    for name in ['preventive_tasks', 'settings', 'deploys', 'outbox', 'jobs', 'proposals', 'events', 'incidents']:
        op.drop_table(name)

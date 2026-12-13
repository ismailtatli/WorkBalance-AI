"""Server-managed versions for stale operational decision protection."""
from alembic import op
import sqlalchemy as sa

revision = '82d15a1e61a0'
down_revision = '4977dcf39129'
branch_labels = None
depends_on = None

TABLES = ('sites', 'installed_machines', 'work_orders', 'technician_profiles', 'technician_skills', 'service_visits')


def upgrade():
    op.execute('''CREATE FUNCTION increment_record_version() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN NEW.version := OLD.version + 1; RETURN NEW; END; $$''')
    for table in TABLES:
        op.add_column(table, sa.Column('version', sa.Integer(), nullable=False, server_default=sa.text('1')))
        op.execute(f'CREATE TRIGGER record_version BEFORE UPDATE ON {table} FOR EACH ROW EXECUTE FUNCTION increment_record_version()')


def downgrade():
    for table in reversed(TABLES):
        op.execute(f'DROP TRIGGER record_version ON {table}')
        op.drop_column(table, 'version')
    op.execute('DROP FUNCTION increment_record_version()')

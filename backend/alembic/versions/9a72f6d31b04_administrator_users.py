"""Versioned user administration and case-insensitive identity uniqueness."""
from alembic import op
import sqlalchemy as sa

revision = '9a72f6d31b04'
down_revision = '82d15a1e61a0'
branch_labels = None
depends_on = None


def upgrade():
    # A case collision fails transactionally; never merge or delete identities.
    op.execute('CREATE UNIQUE INDEX users_email_case_insensitive ON users (lower(email))')
    op.add_column('users', sa.Column('version', sa.Integer(), nullable=False, server_default=sa.text('1')))
    op.execute('CREATE TRIGGER record_version BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION increment_record_version()')


def downgrade():
    op.execute('DROP TRIGGER record_version ON users')
    op.drop_column('users', 'version')
    op.drop_index('users_email_case_insensitive', table_name='users')

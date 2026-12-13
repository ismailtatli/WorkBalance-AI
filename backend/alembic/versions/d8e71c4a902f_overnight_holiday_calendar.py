"""Explicit versioned holiday policy; existing dates/bookings remain unchanged."""
from alembic import op
import sqlalchemy as sa

revision = 'd8e71c4a902f'
down_revision = 'c4a28f9d6e12'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('technician_profiles', sa.Column('holiday_work_dates', sa.JSON(), nullable=False, server_default='[]'))
    op.create_table('scheduling_calendar', sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('holidays', sa.JSON(), nullable=False, server_default='[]'),
        sa.Column('version', sa.Integer(), nullable=False, server_default=sa.text('1')),
        sa.CheckConstraint('id = 1', name='single_scheduling_calendar'))
    op.execute("INSERT INTO scheduling_calendar(id, holidays) VALUES (1, '[]')")
    op.execute('CREATE TRIGGER record_version BEFORE UPDATE ON scheduling_calendar FOR EACH ROW EXECUTE FUNCTION increment_record_version()')


def downgrade():
    op.execute("DO $$ BEGIN IF EXISTS (SELECT 1 FROM scheduling_calendar WHERE holidays::text <> '[]') OR EXISTS (SELECT 1 FROM technician_profiles WHERE holiday_work_dates::text <> '[]') THEN RAISE EXCEPTION 'Calendar permissions prevent downgrade'; END IF; END $$")
    op.drop_table('scheduling_calendar')
    op.drop_column('technician_profiles', 'holiday_work_dates')

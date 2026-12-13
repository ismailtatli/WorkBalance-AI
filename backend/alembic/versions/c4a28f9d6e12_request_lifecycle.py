"""Versioned drafts, information requests and optional legacy intake fields."""
from alembic import op
import sqlalchemy as sa

revision = 'c4a28f9d6e12'
down_revision = '9a72f6d31b04'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('service_requests', sa.Column('version', sa.Integer(), nullable=False, server_default=sa.text('1')))
    for name, length in [('service_type', 24), ('contact_name', 120), ('contact_email', 254), ('contact_phone', 40)]:
        op.add_column('service_requests', sa.Column(name, sa.String(length), nullable=True))
    for name in ('preferred_start', 'preferred_end'):
        op.add_column('service_requests', sa.Column(name, sa.DateTime(timezone=True), nullable=True))
    op.drop_constraint('request_status', 'service_requests', type_='check')
    op.drop_constraint('review_requires_priority', 'service_requests', type_='check')
    op.create_check_constraint('request_status', 'service_requests', "status IN ('DRAFT','SUBMITTED','NEEDS_INFORMATION','ACCEPTED','REJECTED')")
    op.create_check_constraint('review_requires_priority', 'service_requests', "status NOT IN ('ACCEPTED','REJECTED') OR manager_priority IS NOT NULL")
    op.create_check_constraint('request_service_type', 'service_requests', "service_type IS NULL OR service_type IN ('REPAIR','MAINTENANCE','INSPECTION')")
    op.create_check_constraint('request_preferred_window', 'service_requests', '(preferred_start IS NULL AND preferred_end IS NULL) OR (preferred_start IS NOT NULL AND preferred_end IS NOT NULL AND preferred_end > preferred_start)')
    op.execute('CREATE TRIGGER record_version BEFORE UPDATE ON service_requests FOR EACH ROW EXECUTE FUNCTION increment_record_version()')


def downgrade():
    # Never silently convert or discard an in-progress request.
    op.execute("DO $$ BEGIN IF EXISTS (SELECT 1 FROM service_requests WHERE status IN ('DRAFT','NEEDS_INFORMATION')) THEN RAISE EXCEPTION 'Request lifecycle records prevent downgrade'; END IF; END $$")
    op.execute('DROP TRIGGER record_version ON service_requests')
    for name in ('request_status', 'review_requires_priority', 'request_service_type', 'request_preferred_window'):
        op.drop_constraint(name, 'service_requests', type_='check')
    op.create_check_constraint('request_status', 'service_requests', "status IN ('SUBMITTED','ACCEPTED','REJECTED')")
    op.create_check_constraint('review_requires_priority', 'service_requests', "status = 'SUBMITTED' OR manager_priority IS NOT NULL")
    for name in ('version', 'service_type', 'contact_name', 'contact_email', 'contact_phone', 'preferred_start', 'preferred_end'):
        op.drop_column('service_requests', name)

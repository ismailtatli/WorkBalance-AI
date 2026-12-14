"""Private append-only service attachments; existing evidence is untouched."""
from alembic import op
import sqlalchemy as sa

revision = 'e64a1b7c903d'
down_revision = 'd8e71c4a902f'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('visit_attachments',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('visit_id', sa.Integer(), sa.ForeignKey('service_visits.id'), nullable=False),
        sa.Column('uploaded_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('storage_key', sa.String(40), nullable=False, unique=True),
        sa.Column('filename', sa.String(180), nullable=False),
        sa.Column('media_type', sa.String(32), nullable=False),
        sa.Column('size_bytes', sa.Integer(), nullable=False),
        sa.Column('sha256', sa.String(64), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('visit_id', 'sha256', name='visit_attachment_digest'),
        sa.CheckConstraint('size_bytes BETWEEN 1 AND 8388608', name='attachment_size'),
        sa.CheckConstraint("media_type IN ('image/jpeg','image/png','application/pdf')", name='attachment_media'))
    op.create_index('ix_visit_attachments_visit_id', 'visit_attachments', ['visit_id'])
    op.execute('CREATE TRIGGER immutable_history BEFORE UPDATE OR DELETE ON visit_attachments FOR EACH ROW EXECUTE FUNCTION reject_event_mutation()')


def downgrade():
    if op.get_bind().scalar(sa.text('SELECT EXISTS(SELECT 1 FROM visit_attachments)')):
        raise RuntimeError('Attachment evidence must be preserved before downgrade.')
    op.drop_table('visit_attachments')

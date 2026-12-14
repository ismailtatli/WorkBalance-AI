"""Field service domain with separate dispatch, booking, and visit lifecycles."""
from datetime import datetime, timezone
from sqlalchemy import (Column, Integer, String, Boolean, DateTime, ForeignKey, JSON,
                        UniqueConstraint, CheckConstraint, ForeignKeyConstraint, Text, Index, text, func)
from .db import Base
from .concurrency import Versioned

def now():
    return datetime.now(timezone.utc)

class Customer(Base):
    __tablename__ = "customers"
    id = Column(Integer, primary_key=True)
    name = Column(String(160), unique=True, nullable=False)
    synthetic = Column(Boolean, nullable=False, default=False)

class User(Versioned, Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(254), unique=True, nullable=False)
    name = Column(String(120), nullable=False)
    password_hash = Column(Text, nullable=False)
    role = Column(String(24), nullable=False)
    customer_id = Column(ForeignKey("customers.id"))
    active = Column(Boolean, nullable=False, default=True)
    __table_args__ = (
        Index('users_email_case_insensitive', func.lower(email), unique=True),
        CheckConstraint("role IN ('ADMINISTRATOR','CUSTOMER','SERVICE_MANAGER','TECHNICIAN')", name="user_role"),
        CheckConstraint("(role = 'CUSTOMER' AND customer_id IS NOT NULL) OR (role != 'CUSTOMER' AND customer_id IS NULL)", name="user_customer"),
    )

class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    key = Column(String(64), primary_key=True)
    failures = Column(Integer, nullable=False, default=0)
    blocked_until = Column(DateTime(timezone=True))

class Session(Base):
    __tablename__ = "sessions"
    token_hash = Column(String(64), primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False)
    csrf_hash = Column(String(64), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)

class Site(Versioned, Base):
    __tablename__ = "sites"
    id = Column(Integer, primary_key=True)
    customer_id = Column(ForeignKey("customers.id"), nullable=False)
    name = Column(String(160), nullable=False)
    address = Column(String(300), nullable=False)
    location_code = Column(String(80))
    timezone = Column(String(80), nullable=False, server_default="Europe/Istanbul")
    service_region = Column(String(80))
    __table_args__ = (UniqueConstraint("id", "customer_id"), UniqueConstraint("customer_id", "name"))

class MachineModel(Base):
    __tablename__ = "machine_models"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), unique=True, nullable=False)
    manufacturer = Column(String(120), nullable=False)

class InstalledMachine(Versioned, Base):
    __tablename__ = "installed_machines"
    id = Column(Integer, primary_key=True)
    customer_id = Column(ForeignKey("customers.id"), nullable=False)
    site_id = Column(Integer, nullable=False)
    model_id = Column(ForeignKey("machine_models.id"), nullable=False)
    asset_tag = Column(String(80), unique=True, nullable=False)
    serial_number = Column(String(120), unique=True, nullable=False)
    active = Column(Boolean, nullable=False, default=True)
    __table_args__ = (ForeignKeyConstraint(["site_id", "customer_id"], ["sites.id", "sites.customer_id"]),
                      UniqueConstraint("id", "customer_id", "model_id"))

class ServiceTemplate(Base):
    __tablename__ = "service_templates"
    id = Column(Integer, primary_key=True)
    model_id = Column(ForeignKey("machine_models.id"), nullable=False)
    name = Column(String(160), nullable=False)
    version = Column(Integer, nullable=False)
    fields = Column(JSON, nullable=False)
    active = Column(Boolean, nullable=False, default=True)
    __table_args__ = (UniqueConstraint("model_id", "version"), UniqueConstraint("id", "model_id"),
                      CheckConstraint("version > 0", name="template_version_positive"))

class ServiceRequest(Versioned, Base):
    __tablename__ = "service_requests"
    id = Column(Integer, primary_key=True)
    reference = Column(String(40), unique=True, nullable=False)
    customer_id = Column(ForeignKey("customers.id"), nullable=False)
    machine_id = Column(Integer, nullable=False)
    model_id = Column(Integer, nullable=False)
    template_id = Column(Integer, nullable=False)
    template_snapshot = Column(JSON, nullable=False)
    answers = Column(JSON, nullable=False)
    summary = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    customer_urgency = Column(String(16), nullable=False)
    manager_priority = Column(String(16))
    status = Column(String(24), nullable=False, default="SUBMITTED")
    review_note = Column(Text)
    service_type = Column(String(24))
    contact_name = Column(String(120))
    contact_email = Column(String(254))
    contact_phone = Column(String(40))
    preferred_start = Column(DateTime(timezone=True))
    preferred_end = Column(DateTime(timezone=True))
    created_by = Column(ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    __table_args__ = (
        ForeignKeyConstraint(["machine_id", "customer_id", "model_id"], ["installed_machines.id", "installed_machines.customer_id", "installed_machines.model_id"]),
        ForeignKeyConstraint(["template_id", "model_id"], ["service_templates.id", "service_templates.model_id"]),
        CheckConstraint("status IN ('DRAFT','SUBMITTED','NEEDS_INFORMATION','ACCEPTED','REJECTED')", name="request_status"),
        CheckConstraint("customer_urgency IN ('LOW','NORMAL','HIGH','CRITICAL')", name="request_urgency"),
        CheckConstraint("manager_priority IS NULL OR manager_priority IN ('LOW','NORMAL','HIGH','CRITICAL')", name="request_priority"),
        CheckConstraint("status NOT IN ('ACCEPTED','REJECTED') OR manager_priority IS NOT NULL", name="review_requires_priority"),
        CheckConstraint("service_type IS NULL OR service_type IN ('REPAIR','MAINTENANCE','INSPECTION')", name="request_service_type"),
        CheckConstraint("(preferred_start IS NULL AND preferred_end IS NULL) OR (preferred_start IS NOT NULL AND preferred_end IS NOT NULL AND preferred_end > preferred_start)", name="request_preferred_window"),
    )

class WorkOrder(Versioned, Base):
    __tablename__ = "work_orders"
    id = Column(Integer, primary_key=True)
    reference = Column(String(40), unique=True, nullable=False)
    request_id = Column(ForeignKey("service_requests.id"), unique=True, nullable=False)
    status = Column(String(24), nullable=False, default="OPEN")
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    duration_minutes = Column(Integer, nullable=False, server_default="60")
    appointment_start = Column(DateTime(timezone=True))
    appointment_end = Column(DateTime(timezone=True))
    scheduling_reason = Column(String(80))
    service_complexity = Column(String(16), nullable=False, server_default="STANDARD")
    checklist = Column(JSON, nullable=False, default=lambda: ['Safety isolation confirmed', 'Service checks completed'], server_default='["Safety isolation confirmed", "Service checks completed"]')
    __table_args__ = (
        CheckConstraint("status IN ('OPEN','ON_HOLD','SCHEDULED','IN_SERVICE','AWAITING_REVIEW','CLOSED','FOLLOW_UP_REQUIRED','CANCELLED')", name="work_order_status"),
        CheckConstraint("duration_minutes BETWEEN 15 AND 480", name="order_duration"),
        CheckConstraint("service_complexity IN ('LOW','STANDARD','HIGH')", name="order_complexity"),
        CheckConstraint("(appointment_start IS NULL AND appointment_end IS NULL) OR (appointment_start IS NOT NULL AND appointment_end > appointment_start)", name="order_window"),
    )

class AuditEvent(Base):
    __tablename__ = "audit_events"
    id = Column(Integer, primary_key=True)
    actor_id = Column(ForeignKey("users.id"), nullable=False)
    entity_type = Column(String(40), nullable=False)
    entity_id = Column(Integer, nullable=False)
    action = Column(String(60), nullable=False)
    details = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)

class TechnicianProfile(Versioned, Base):
    __tablename__ = "technician_profiles"
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), unique=True, nullable=False)
    home_location = Column(String(200))
    base_location = Column(String(80))
    service_region = Column(String(80))
    timezone = Column(String(80), nullable=False, server_default="Europe/Istanbul")
    work_hours = Column(JSON, nullable=False, default=dict, server_default='{}')
    holiday_work_dates = Column(JSON, nullable=False, default=list, server_default='[]')
    active = Column(Boolean, nullable=False, server_default=text('true'))


class SchedulingCalendar(Versioned, Base):
    __tablename__ = 'scheduling_calendar'
    id = Column(Integer, primary_key=True)
    holidays = Column(JSON, nullable=False, server_default='[]')
    __table_args__ = (CheckConstraint('id = 1', name='single_scheduling_calendar'),)

class Skill(Base):
    __tablename__ = "skills"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), unique=True, nullable=False)
    model_id = Column(ForeignKey("machine_models.id"))

class TechnicianSkill(Versioned, Base):
    __tablename__ = "technician_skills"
    technician_id = Column(ForeignKey("technician_profiles.id"), primary_key=True)
    skill_id = Column(ForeignKey("skills.id"), primary_key=True)
    verified_by = Column(ForeignKey("users.id"))
    verified_at = Column(DateTime(timezone=True))
    level = Column(Integer, nullable=False, server_default="1")
    certification = Column(String(160))
    valid_until = Column(DateTime(timezone=True))
    __table_args__ = (CheckConstraint("level BETWEEN 1 AND 5", name="competency_level"),)

class Booking(Base):
    __tablename__ = "bookings"
    id = Column(Integer, primary_key=True)
    work_order_id = Column(ForeignKey("work_orders.id"), nullable=False)
    technician_id = Column(ForeignKey("technician_profiles.id"), nullable=False)
    starts_at = Column(DateTime(timezone=True), nullable=False)
    ends_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(16), nullable=False, server_default="CONFIRMED")
    location_code = Column(String(80))
    dispatch_run_id = Column(ForeignKey("dispatch_runs.id"))
    candidate_id = Column(ForeignKey("dispatch_candidates.id"), unique=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now, server_default=text('now()'))
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="booking_interval"),
        CheckConstraint("status IN ('CONFIRMED','COMPLETED','CANCELLED')", name="booking_status"),
        Index('one_confirmed_booking_per_order', 'work_order_id', unique=True, postgresql_where=text("status = 'CONFIRMED'")),
    )

class ServiceVisit(Versioned, Base):
    __tablename__ = "service_visits"
    id = Column(Integer, primary_key=True)
    booking_id = Column(ForeignKey("bookings.id"), unique=True, nullable=False)
    notes = Column(Text)
    completed_at = Column(DateTime(timezone=True))
    status = Column(String(20), nullable=False, server_default="SCHEDULED")
    checklist_results = Column(JSON, nullable=False, default=dict, server_default='{}')
    outcome = Column(String(16))
    unresolved_reason = Column(String(80))
    evidence = Column(Text)
    verified_by = Column(ForeignKey("users.id"))
    verified_at = Column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("status IN ('SCHEDULED','TRAVELING','ON_SITE','SUBMITTED','VERIFIED','RETURNED','CANCELLED')", name="visit_status"),
        CheckConstraint("outcome IS NULL OR outcome IN ('RESOLVED','UNRESOLVED')", name="visit_outcome"),
    )


class ModelSkillRequirement(Base):
    __tablename__ = 'model_skill_requirements'
    model_id = Column(ForeignKey('machine_models.id'), primary_key=True)
    skill_id = Column(ForeignKey('skills.id'), primary_key=True)
    min_level = Column(Integer, nullable=False, server_default='3')
    requires_certificate = Column(Boolean, nullable=False, server_default=text('true'))
    __table_args__ = (CheckConstraint('min_level BETWEEN 1 AND 5', name='model_required_level'),)

class SkillRequirement(Base):
    __tablename__ = 'skill_requirements'
    work_order_id = Column(ForeignKey('work_orders.id'), primary_key=True)
    skill_id = Column(ForeignKey('skills.id'), primary_key=True)
    min_level = Column(Integer, nullable=False)
    requires_certificate = Column(Boolean, nullable=False)
    __table_args__ = (CheckConstraint('min_level BETWEEN 1 AND 5', name='order_required_level'),)

class Availability(Base):
    __tablename__ = 'availability'
    id = Column(Integer, primary_key=True)
    technician_id = Column(ForeignKey('technician_profiles.id'), nullable=False)
    starts_at = Column(DateTime(timezone=True), nullable=False)
    ends_at = Column(DateTime(timezone=True), nullable=False)
    __table_args__ = (CheckConstraint('ends_at > starts_at', name='availability_interval'), UniqueConstraint('technician_id', 'starts_at', 'ends_at'))

class TechnicianLeave(Base):
    __tablename__ = 'technician_leave'
    id = Column(Integer, primary_key=True)
    technician_id = Column(ForeignKey('technician_profiles.id'), nullable=False)
    starts_at = Column(DateTime(timezone=True), nullable=False)
    ends_at = Column(DateTime(timezone=True), nullable=False)
    reason = Column(String(200), nullable=False)
    __table_args__ = (CheckConstraint('ends_at > starts_at', name='leave_interval'), UniqueConstraint('technician_id', 'starts_at', 'ends_at'))

class TravelMatrix(Base):
    __tablename__ = 'travel_matrices'
    id = Column(Integer, primary_key=True)
    version = Column(String(80), unique=True, nullable=False)
    minutes = Column(JSON, nullable=False)
    description = Column(String(300), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)

class DispatchRun(Base):
    __tablename__ = 'dispatch_runs'
    id = Column(Integer, primary_key=True)
    actor_id = Column(ForeignKey('users.id'), nullable=False)
    method = Column(String(30), nullable=False)
    policy_version = Column(String(60), nullable=False)
    input_snapshot = Column(JSON, nullable=False)
    input_hash = Column(String(64), nullable=False)
    solver_status = Column(String(24), nullable=False)
    stage_statuses = Column(JSON, nullable=False)
    selected_options = Column(JSON, nullable=False)
    comparisons = Column(JSON, nullable=False)
    fallback_used = Column(Boolean, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)

class DispatchCandidate(Base):
    __tablename__ = 'dispatch_candidates'
    id = Column(Integer, primary_key=True)
    run_id = Column(ForeignKey('dispatch_runs.id'), nullable=False)
    work_order_id = Column(ForeignKey('work_orders.id'), nullable=False)
    technician_id = Column(ForeignKey('technician_profiles.id'), nullable=False)
    starts_at = Column(DateTime(timezone=True))
    ends_at = Column(DateTime(timezone=True))
    eligible = Column(Boolean, nullable=False)
    exclusion_reasons = Column(JSON, nullable=False)
    estimated_travel_minutes = Column(Integer)
    workload_minutes = Column(Integer)
    selected = Column(Boolean, nullable=False, default=False)
    booking_reason = Column(String(80))
    input_hash = Column(String(64), nullable=False)
    policy_version = Column(String(60), nullable=False)

class ServiceEvent(Base):
    __tablename__ = 'service_events'
    id = Column(Integer, primary_key=True)
    visit_id = Column(ForeignKey('service_visits.id'), nullable=False)
    actor_id = Column(ForeignKey('users.id'), nullable=False)
    action = Column(String(60), nullable=False)
    details = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)

class VisitAttachment(Base):
    __tablename__ = 'visit_attachments'
    id = Column(Integer, primary_key=True)
    visit_id = Column(ForeignKey('service_visits.id'), nullable=False, index=True)
    uploaded_by = Column(ForeignKey('users.id'), nullable=False)
    storage_key = Column(String(40), nullable=False, unique=True)
    filename = Column(String(180), nullable=False)
    media_type = Column(String(32), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    sha256 = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    __table_args__ = (
        UniqueConstraint('visit_id', 'sha256', name='visit_attachment_digest'),
        CheckConstraint('size_bytes BETWEEN 1 AND 8388608', name='attachment_size'),
        CheckConstraint("media_type IN ('image/jpeg','image/png','application/pdf')", name='attachment_media'),
    )

from sqlalchemy.dialects.postgresql import ExcludeConstraint
Booking.__table__.append_constraint(ExcludeConstraint(
    (Booking.technician_id, '='),
    (func.tstzrange(Booking.starts_at, Booking.ends_at, '[)'), '&&'),
    where=text("status IN ('CONFIRMED','COMPLETED')"), using='gist', name='technician_booking_no_overlap'))


class ServiceTeam(Base):
    __tablename__ = 'service_teams'
    id = Column(Integer, primary_key=True)
    name = Column(String(120), unique=True, nullable=False)

class TechnicianTeam(Base):
    __tablename__ = 'technician_teams'
    technician_id = Column(ForeignKey('technician_profiles.id'), primary_key=True)
    team_id = Column(ForeignKey('service_teams.id'), primary_key=True)

class ManagerTeam(Base):
    __tablename__ = 'manager_teams'
    manager_id = Column(ForeignKey('users.id'), primary_key=True)
    team_id = Column(ForeignKey('service_teams.id'), primary_key=True)
    can_view_evidence = Column(Boolean, nullable=False, server_default=text('false'))
    can_export = Column(Boolean, nullable=False, server_default=text('false'))

class UserPermission(Base):
    __tablename__ = 'user_permissions'
    user_id = Column(ForeignKey('users.id'), primary_key=True)
    permission = Column(String(80), primary_key=True)
    __table_args__ = (CheckConstraint("permission IN ('MANAGE_REPORT_ACCESS')", name='known_user_permission'),)

class ReportAccessGrant(Base):
    __tablename__ = 'report_access_grants'
    user_id = Column(ForeignKey('users.id'), primary_key=True)
    technician_id = Column(ForeignKey('technician_profiles.id'), primary_key=True)
    can_read = Column(Boolean, nullable=False, server_default=text('false'))
    can_view_evidence = Column(Boolean, nullable=False, server_default=text('false'))
    can_export = Column(Boolean, nullable=False, server_default=text('false'))
    granted_by = Column(ForeignKey('users.id'), nullable=False)
    __table_args__ = (CheckConstraint('can_read OR (NOT can_view_evidence AND NOT can_export)', name='report_grant_requires_read'),)

class CustomerFeedback(Base):
    __tablename__ = 'customer_feedback'
    id = Column(Integer, primary_key=True)
    visit_id = Column(ForeignKey('service_visits.id'), unique=True, nullable=False)
    customer_user_id = Column(ForeignKey('users.id'), nullable=False)
    rating = Column(Integer, nullable=False)
    comment = Column(String(1000))
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    __table_args__ = (CheckConstraint('rating BETWEEN 1 AND 5', name='feedback_rating'),)

class ReportSnapshot(Base):
    __tablename__ = 'report_snapshots'
    id = Column(Integer, primary_key=True)
    technician_id = Column(ForeignKey('technician_profiles.id'), nullable=False)
    period_start = Column(DateTime(timezone=True), nullable=False)
    period_end = Column(DateTime(timezone=True), nullable=False)
    formula_version = Column(String(80), nullable=False)
    evidence_hash = Column(String(64), nullable=False)
    revision = Column(Integer, nullable=False)
    report = Column(JSON, nullable=False)
    evidence = Column(JSON, nullable=False)
    created_by = Column(ForeignKey('users.id'), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    __table_args__ = (
        UniqueConstraint('technician_id','period_start','period_end','formula_version','evidence_hash',name='unique_report_evidence'),
        UniqueConstraint('technician_id','period_start','period_end','formula_version','revision',name='unique_report_revision'),
        CheckConstraint('period_end > period_start', name='report_period'),
        CheckConstraint('revision > 0', name='positive_report_revision'),
    )

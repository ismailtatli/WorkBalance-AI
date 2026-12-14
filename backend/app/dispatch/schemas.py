from datetime import datetime, date, time
from typing import Literal, Optional
from pydantic import Field, StrictBool, model_validator, field_validator
from ..schemas import Input
from .policy import utc, zone

class Interval(Input):
    starts_at: datetime
    ends_at: datetime
    @model_validator(mode='after')
    def check_interval(self):
        if any(value.tzinfo is None or value.utcoffset() is None for value in (self.starts_at, self.ends_at)):
            raise ValueError('Başlangıç ve bitiş saat dilimi bilgisi içermelidir.')
        self.starts_at, self.ends_at = utc(self.starts_at), utc(self.ends_at)
        if self.ends_at <= self.starts_at:
            raise ValueError('Bitiş başlangıçtan sonra olmalıdır; gece aralığında ertesi günün tarihini seçin.')
        return self

class LeaveInput(Interval):
    reason: str = Field(min_length=5, max_length=200)

class TechnicianInput(Input):
    base_location: str = Field(min_length=2, max_length=80)
    service_region: str = Field(min_length=2, max_length=80)
    timezone: str = Field(max_length=80)
    work_hours: dict[str, list[str]]
    active: bool = True
    holiday_work_dates: list[str] = Field(default_factory=list, max_length=366)

    @field_validator('holiday_work_dates')
    @classmethod
    def valid_approvals(cls, values):
        return calendar_dates(values)
    @field_validator('timezone')
    @classmethod
    def valid_zone(cls, value):
        zone(value); return value
    @field_validator('work_hours')
    @classmethod
    def valid_hours(cls, values):
        if not values:
            raise ValueError('En az bir çalışma günü tanımlayın.')
        intervals = []
        for day, hours in values.items():
            if day not in [str(i) for i in range(7)] or len(hours) != 2:
                raise ValueError('0–6 günleri için başlangıç ve bitiş saati girin.')
            try:
                opening, closing = (time.fromisoformat(value) for value in hours)
            except ValueError:
                raise ValueError('Geçerli vardiya saatleri girin.')
            if opening.tzinfo or closing.tzinfo or opening == closing:
                raise ValueError('Başlangıç ve bitiş farklı yerel saatler olmalıdır; gece vardiyası ertesi gün biter.')
            start = int(day)*86400 + opening.hour*3600 + opening.minute*60 + opening.second + opening.microsecond/1000000
            end = int(day)*86400 + closing.hour*3600 + closing.minute*60 + closing.second + closing.microsecond/1000000
            if closing < opening:
                end += 86400
            for previous_start, previous_end in intervals:
                if any(start < previous_end+offset and end > previous_start+offset for offset in (-604800, 0, 604800)):
                    raise ValueError('Haftalık vardiyalar gece yarısı veya hafta sınırında çakışamaz.')
            intervals.append((start, end))
        return values


def calendar_dates(values):
    if len(set(values)) != len(values):
        raise ValueError('Tarihler yinelenemez.')
    for value in values:
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError()
        except ValueError:
            raise ValueError('Tarihleri YYYY-AA-GG biçiminde girin.')
    return sorted(values)


class CalendarInput(Input):
    holidays: list[str] = Field(max_length=366)
    _dates = field_validator('holidays')(calendar_dates)

class TechnicianCreate(TechnicianInput):
    user_id: int = Field(gt=0)

class SkillInput(Input):
    name: str = Field(min_length=3, max_length=120)
    model_id: int = Field(gt=0)

class SkillAssignment(Input):
    skill_id: int = Field(gt=0)
    level: int = Field(ge=1, le=5)
    verified: bool
    certification: Optional[str] = Field(default=None, max_length=160)
    valid_until: Optional[datetime] = None
    @field_validator('valid_until')
    @classmethod
    def aware_expiry(cls, value):
        return utc(value) if value else None

class RequirementInput(Input):
    skill_id: int = Field(gt=0)
    min_level: int = Field(ge=1, le=5)
    requires_certificate: bool = True

class PlanningInput(Input):
    service_complexity: Literal['LOW', 'STANDARD', 'HIGH'] = 'STANDARD'
    appointment_start: datetime
    appointment_end: datetime
    duration_minutes: int = Field(ge=15, le=480)
    requirements: list[RequirementInput] = Field(min_length=1, max_length=20)
    checklist: list[str] = Field(min_length=1, max_length=20)
    @model_validator(mode='after')
    def validate_plan(self):
        self.appointment_start, self.appointment_end = utc(self.appointment_start), utc(self.appointment_end)
        if (self.appointment_end - self.appointment_start).total_seconds() < self.duration_minutes * 60:
            raise ValueError("Randevu aralığı servis süresinin tamamını kapsamalıdır.")
        if len(set(r.skill_id for r in self.requirements)) != len(self.requirements):
            raise ValueError("Gereksinimlerin beceri kimlikleri benzersiz olmalıdır.")
        if len(set(self.checklist)) != len(self.checklist) or any(not s.strip() or len(s) > 160 for s in self.checklist):
            raise ValueError("Kontrol listesi maddeleri benzersiz, dolu ve en fazla 160 karakter olmalıdır.")
        return self

class SiteLocationInput(Input):
    location_code: str = Field(min_length=2, max_length=80)
    timezone: str = Field(max_length=80)
    service_region: str = Field(min_length=2, max_length=80)
    @field_validator('timezone')
    @classmethod
    def valid_zone(cls, value):
        zone(value); return value

class MatrixInput(Input):
    version: str = Field(min_length=3, max_length=80)
    description: str = Field(min_length=10, max_length=300)
    minutes: dict[str, dict[str, int]]
    @field_validator('minutes', mode='before')
    @classmethod
    def valid_matrix(cls, matrix):
        if not isinstance(matrix, dict) or not 1 <= len(matrix) <= 100:
            raise ValueError("1–100 yönlü başlangıç konumu tanımlayın.")
        for origin, destinations in matrix.items():
            if not origin or len(origin) > 80 or not isinstance(destinations, dict) or len(destinations) > 100:
                raise ValueError("Matris başlangıç konumu geçersiz.")
            for destination, minutes in destinations.items():
                if not destination or len(destination) > 80 or type(minutes) is not int or not 0 <= minutes <= 1440:
                    raise ValueError("Yol süresi 0–1440 arasında tam sayı dakika olmalıdır.")
        return matrix

class DispatchInput(Input):
    work_order_ids: list[int] = Field(min_length=1, max_length=10)
    method: Literal['B1_FIRST_FEASIBLE', 'B2_NEAREST_ELIGIBLE', 'B3_EARLIEST_FEASIBLE', 'B4_CP_SAT'] = 'B4_CP_SAT'
    automatic_booking: bool = True
    timeout_seconds: float = Field(default=3.0, ge=0.0, le=10.0)

class ReasonInput(Input):
    note: str = Field(min_length=10, max_length=2000)

class VisitUpdate(Input):
    status: Literal['TRAVELING', 'ON_SITE', 'SUBMITTED']
    notes: Optional[str] = Field(default=None, max_length=5000)
    checklist_results: dict[str, StrictBool] = Field(default_factory=dict)
    outcome: Optional[Literal['RESOLVED', 'UNRESOLVED']] = None
    unresolved_reason: Optional[str] = Field(default=None, max_length=80)
    evidence: Optional[str] = Field(default=None, max_length=5000)

class VerificationInput(ReasonInput):
    decision: Literal['VERIFY', 'RETURN']


class ReplanningInput(Input):
    work_order_version: int = Field(ge=1, strict=True)
    appointment_start: Optional[datetime] = None
    appointment_end: Optional[datetime] = None

    @model_validator(mode='after')
    def window(self):
        if (self.appointment_start is None) != (self.appointment_end is None):
            raise ValueError('Planlama aralığının başlangıç ve bitişini birlikte girin.')
        if self.appointment_start is not None:
            if any(value.tzinfo is None or value.utcoffset() is None for value in (self.appointment_start, self.appointment_end)):
                raise ValueError('Planlama aralığı saat dilimi bilgisi içermelidir.')
            self.appointment_start, self.appointment_end = utc(self.appointment_start), utc(self.appointment_end)
            if self.appointment_end <= self.appointment_start:
                raise ValueError('Planlama bitişi başlangıçtan sonra olmalıdır.')
        return self


class ReplacementInput(ReasonInput):
    candidate_id: int = Field(gt=0, strict=True)
    work_order_version: int = Field(ge=1, strict=True)

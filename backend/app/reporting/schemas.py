from datetime import datetime, timedelta
from typing import Optional
from pydantic import Field, model_validator
from ..schemas import Input
from ..dispatch.policy import utc

class GenerateReport(Input):
    technician_id: int = Field(gt=0)
    period_start: datetime
    period_end: datetime
    formula_version: str = Field(default='service-evidence-v1', max_length=80)
    @model_validator(mode='after')
    def period(self):
        self.period_start, self.period_end = utc(self.period_start), utc(self.period_end)
        if not timedelta(0) < self.period_end - self.period_start <= timedelta(days=366):
            raise ValueError("Raporlama dönemi pozitif ve en fazla 366 gün olmalıdır; bitiş dahil değildir.")
        return self

class FeedbackInput(Input):
    rating: int = Field(ge=1, le=5, strict=True)
    comment: Optional[str] = Field(default=None, max_length=1000)

class TeamInput(Input):
    name: str = Field(min_length=3, max_length=120)

class TeamMemberInput(Input):
    technician_id: int = Field(gt=0)
    team_id: int = Field(gt=0)

class ManagerTeamInput(Input):
    manager_id: int = Field(gt=0)
    team_id: int = Field(gt=0)
    can_view_evidence: bool = False
    can_export: bool = False

class GrantInput(Input):
    user_id: int = Field(gt=0)
    technician_id: int = Field(gt=0)
    can_read: bool
    can_view_evidence: bool = False
    can_export: bool = False
    reason: str = Field(min_length=10, max_length=1000)
    @model_validator(mode='after')
    def consistent(self):
        if not self.can_read and (self.can_export or self.can_view_evidence):
            raise ValueError("Kanıt ve dışa aktarma izinleri için rapor okuma izni gerekir.")
        return self

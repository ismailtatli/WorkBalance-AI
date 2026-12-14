from typing import Literal, Optional, Union
from datetime import datetime, timezone
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
import re

Priority = Literal['LOW', 'NORMAL', 'HIGH', 'CRITICAL']

class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

class Login(Input):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=False)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)

class CustomerInput(Input):
    name: str = Field(min_length=2, max_length=160)

class SiteInput(Input):
    customer_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=160)
    address: str = Field(min_length=3, max_length=300)

class SiteUpdate(Input):
    name: str = Field(min_length=2, max_length=160)
    address: str = Field(min_length=3, max_length=300)

class ModelInput(Input):
    name: str = Field(min_length=2, max_length=120)
    manufacturer: str = Field(min_length=2, max_length=120)

class MachineInput(Input):
    customer_id: int = Field(gt=0)
    site_id: int = Field(gt=0)
    model_id: int = Field(gt=0)
    asset_tag: str = Field(min_length=2, max_length=80)
    serial_number: str = Field(min_length=2, max_length=120)

class MachineUpdate(Input):
    asset_tag: str = Field(min_length=2, max_length=80)
    serial_number: str = Field(min_length=2, max_length=120)
    active: bool

class TemplateField(Input):
    key: str = Field(pattern=r'^[a-z][a-z0-9_]{0,49}$')
    label: str = Field(min_length=1, max_length=100)
    type: Literal['text', 'number', 'boolean', 'select']
    required: bool = True
    options: list[str] = Field(default_factory=list, max_length=30)

    @model_validator(mode='after')
    def valid_options(self):
        if self.type == 'select' and (not self.options or len(set(self.options)) != len(self.options)):
            raise ValueError("Seçim alanlarının seçenekleri benzersiz olmalıdır.")
        if any(not x.strip() or len(x) > 100 for x in self.options):
            raise ValueError("Seçenekler 1–100 karakter olmalıdır.")
        if self.type != 'select' and self.options:
            raise ValueError("Yalnızca seçim alanları seçenek içerebilir.")
        return self

class TemplateInput(Input):
    model_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=160)
    fields: list[TemplateField] = Field(min_length=1, max_length=30)

    @field_validator('fields')
    @classmethod
    def unique_keys(cls, fields):
        if len(set(f.key for f in fields)) != len(fields):
            raise ValueError("Alan anahtarları benzersiz olmalıdır.")
        return fields

class RequestContent(Input):
    summary: str = Field(default='', max_length=200)
    description: str = Field(default='', max_length=5000)
    customer_urgency: Priority = 'NORMAL'
    answers: dict = Field(default_factory=dict)
    service_type: Optional[Literal['REPAIR', 'MAINTENANCE', 'INSPECTION']] = None
    contact_name: Optional[str] = Field(default=None, max_length=120)
    contact_email: Optional[str] = Field(default=None, max_length=254)
    contact_phone: Optional[str] = Field(default=None, max_length=40)
    preferred_start: Optional[datetime] = None
    preferred_end: Optional[datetime] = None

    @field_validator('contact_email')
    @classmethod
    def valid_email(cls, value):
        if value and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', value):
            raise ValueError('Geçerli bir iletişim e-postası girin.')
        return value or None

    @field_validator('contact_phone')
    @classmethod
    def valid_phone(cls, value):
        if value and (not re.fullmatch(r'[+0-9() .-]+', value) or not 7 <= len(re.sub(r'\D', '', value)) <= 20):
            raise ValueError('Geçerli bir iletişim telefonu girin.')
        return value or None

    @field_validator('preferred_start', 'preferred_end')
    @classmethod
    def aware_window(cls, value):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError('Tercih edilen zaman dilimi saat dilimi bilgisi içermelidir.')
        return value.astimezone(timezone.utc) if value is not None else None

    @model_validator(mode='after')
    def valid_window(self):
        if (self.preferred_start is None) != (self.preferred_end is None) or (self.preferred_start is not None and self.preferred_end <= self.preferred_start):
            raise ValueError('Tercih edilen aralığın başlangıç ve bitişini birlikte girin; bitiş başlangıçtan sonra olmalıdır.')
        return self


class RequestDraftInput(RequestContent):
    machine_id: int = Field(gt=0)
    template_id: int = Field(gt=0)


class RequestInput(RequestDraftInput):
    summary: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=10, max_length=5000)

class ReviewInput(Input):
    decision: Literal['ACCEPT', 'REJECT', 'REQUEST_INFORMATION']
    manager_priority: Optional[Priority] = None
    note: str = Field(min_length=5, max_length=2000)

    @model_validator(mode='after')
    def priority_for_decision(self):
        if self.decision != 'REQUEST_INFORMATION' and self.manager_priority is None:
            raise ValueError('Kabul veya ret kararı için yönetici önceliği seçin.')
        return self

class WorkOrderUpdate(Input):
    status: Literal['OPEN', 'ON_HOLD', 'CANCELLED']
    note: str = Field(min_length=5, max_length=2000)

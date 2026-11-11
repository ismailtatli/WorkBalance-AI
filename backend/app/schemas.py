from typing import Literal, Optional, Union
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
            raise ValueError('Select fields require unique options.')
        if any(not x.strip() or len(x) > 100 for x in self.options):
            raise ValueError('Options must be 1 to 100 characters.')
        if self.type != 'select' and self.options:
            raise ValueError('Only select fields accept options.')
        return self

class TemplateInput(Input):
    model_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=160)
    fields: list[TemplateField] = Field(min_length=1, max_length=30)

    @field_validator('fields')
    @classmethod
    def unique_keys(cls, fields):
        if len(set(f.key for f in fields)) != len(fields):
            raise ValueError('Field keys must be unique.')
        return fields

class RequestInput(Input):
    machine_id: int = Field(gt=0)
    template_id: int = Field(gt=0)
    summary: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=10, max_length=5000)
    customer_urgency: Priority
    answers: dict = Field(default_factory=dict)

class ReviewInput(Input):
    decision: Literal['ACCEPT', 'REJECT']
    manager_priority: Priority
    note: str = Field(min_length=5, max_length=2000)

class WorkOrderUpdate(Input):
    status: Literal['OPEN', 'ON_HOLD', 'CANCELLED']
    note: str = Field(min_length=5, max_length=2000)

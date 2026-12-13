from typing import Literal, Optional
import re
from pydantic import ConfigDict, Field, SecretStr, StrictBool, field_validator, model_validator
from .schemas import Input

Role = Literal['ADMINISTRATOR', 'SERVICE_MANAGER', 'TECHNICIAN', 'CUSTOMER']


class UserCreate(Input):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=False)
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=254)
    password: SecretStr
    role: Role
    customer_id: Optional[int] = Field(default=None, gt=0)
    active: StrictBool = True

    @field_validator('name', mode='before')
    @classmethod
    def clean_name(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator('email')
    @classmethod
    def clean_email(cls, value):
        value = value.strip().lower()
        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', value):
            raise ValueError('Geçerli bir e-posta adresi girin.')
        return value

    @field_validator('password')
    @classmethod
    def valid_password(cls, value):
        raw = value.get_secret_value()
        if not 12 <= len(raw) <= 128 or not raw.strip():
            raise ValueError('Parola 12–128 karakter olmalıdır ve yalnızca boşluk içeremez.')
        return value

    @model_validator(mode='after')
    def ownership(self):
        if (self.role == 'CUSTOMER') != (self.customer_id is not None):
            raise ValueError('Müşteri rolü için kurum seçin; diğer roller kuruma bağlanamaz.')
        return self


class UserUpdate(Input):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    role: Optional[Role] = None
    active: Optional[StrictBool] = None

    @model_validator(mode='after')
    def changes(self):
        if not self.model_fields_set or any(getattr(self, key) is None for key in self.model_fields_set):
            raise ValueError('En az bir değişiklik seçin; güncellenen alanlar boş bırakılamaz.')
        return self

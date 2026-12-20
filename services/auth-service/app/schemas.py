"""Request and response shapes. Pydantic rejects invalid input with HTTP 422."""
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, EmailStr, Field


class Role(str, Enum):
    manager = "manager"
    staff = "staff"
    charity_coordinator = "charity_coordinator"
    # "admin" is deliberately not offered here: admins cannot self-register.


class OrganisationType(str, Enum):
    store = "store"
    charity = "charity"


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=200)
    role: Role
    organisation_name: str = Field(min_length=1, max_length=200)
    organisation_type: OrganisationType


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: str
    email: EmailStr
    full_name: str
    role: str
    organisation_id: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class AdminUserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    organisation_id: str
    organisation_name: str
    created_at: datetime


class AdminOrganisationOut(BaseModel):
    id: str
    name: str
    type: str
    user_count: int

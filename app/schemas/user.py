import uuid 
from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, ConfigDict
from app.models.user import UserRole

class UserCreate(BaseModel):
    """Esquema para la creación de un nuevo usuario."""
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=120)

class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)

class UserStatusUpdate(BaseModel):
    is_active: bool

class UserPublic(BaseModel):
    """Esquema para la representación pública de un usuario."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str | None
    role: UserRole
    is_active: bool
    created_at: datetime
    updated_at: datetime
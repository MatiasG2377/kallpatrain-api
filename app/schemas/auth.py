from pydantic import BaseModel, EmailStr, Field

class LoginRequest(BaseModel):
    """Esquema para la solicitud de inicio de sesión."""
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

class TokenResponse(BaseModel):
    """Esquema para la respuesta de token de acceso."""
    access_token: str
    token_type: str = "bearer"
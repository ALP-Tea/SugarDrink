from typing import Literal, Optional
from pydantic import BaseModel, Field

class RegisterRequest(BaseModel):
    user_id: str = Field(..., min_length=2, max_length=50)
    password: str = Field(..., min_length=6, max_length=128)
    bind_email: Optional[str] = Field(None, max_length=255)
    role: Literal["normal_user", "store_owner"] = "normal_user"

class LoginRequest(BaseModel):
    user_id: str = Field(..., min_length=2, max_length=50)
    password: str = Field(..., min_length=6, max_length=128)

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    role: str
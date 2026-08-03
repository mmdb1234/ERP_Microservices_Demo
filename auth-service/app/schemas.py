from pydantic import BaseModel, EmailStr
from typing import Optional


class UserCreate(BaseModel):
    username: str
    email: str
    password: str
    roles: list[str] = ["user"]


class UserLogin(BaseModel):
    username: str
    password: str
    device_id: str = "default"


class UserOut(BaseModel):
    id: str
    username: str
    email: str
    is_active: bool
    roles: list[str]


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class VerifyTokenRequest(BaseModel):
    token: str


class VerifyTokenResponse(BaseModel):
    valid: bool
    user_id: str = ""
    username: str = ""
    email: str = ""
    roles: list[str] = []
    session_id: str = ""
    expires_at: int = 0
    reason: str = ""


class LogoutRequest(BaseModel):
    token: str


class LogoutResponse(BaseModel):
    success: bool
    message: str


class RevokeAllRequest(BaseModel):
    user_id: str


class RevokeAllResponse(BaseModel):
    success: bool
    sessions_revoked: int


class NotificationEvent(BaseModel):
    user_id: str
    title: str
    message: str
    channel: str = "in_app"
    priority: str = "normal"
    source_service: str = "auth-service"
    correlation_id: str = ""
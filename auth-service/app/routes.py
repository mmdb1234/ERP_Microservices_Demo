import logging
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .database import SessionLocal, engine, Base
from .models import User
from .schemas import (
    UserCreate,
    UserLogin,
    UserOut,
    TokenResponse,
    VerifyTokenRequest,
    VerifyTokenResponse,
    LogoutRequest,
    LogoutResponse,
    RevokeAllRequest,
    RevokeAllResponse,
    NotificationEvent,
)
from .security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
    extract_token_from_header,
)
from .session_store import store

logger = logging.getLogger("erp.auth.routes")

Base.metadata.create_all(bind=engine)

router = APIRouter(prefix="/auth", tags=["authentication"])
security_scheme = HTTPBearer(auto_error=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
    db: Session = Depends(get_db),
) -> User:
    auth_header = credentials.credentials if credentials else None
    token = extract_token_from_header(auth_header)
    if not token:
        raise HTTPException(status_code=401, detail="Missing token")

    payload = decode_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    user_id = payload.get("sub", "")
    session_id = payload.get("sid", "")
    token_version = payload.get("ver", 0)

    stored_version = store.get_token_version(user_id)
    if stored_version != token_version:
        raise HTTPException(status_code=401, detail="Token revoked")

    if not store.is_session_active(session_id):
        raise HTTPException(status_code=401, detail="Session invalid")

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User inactive")

    return user


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, db: Session = Depends(get_db)):
    existing = db.query(User).filter(
        (User.username == payload.username) | (User.email == payload.email)
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Username or email already exists")

    user_id = str(uuid.uuid4())
    user = User(
        id=user_id,
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        roles=",".join(payload.roles),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    session_id = store.create_session(user_id, payload.username)
    token_version = store.get_token_version(user_id)
    access_token = create_access_token(user_id, session_id, token_version)
    refresh_token = create_refresh_token(user_id, session_id, token_version)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=3600,
        user=UserOut(
            id=user.id,
            username=user.username,
            email=user.email,
            is_active=user.is_active,
            roles=user.roles.split(",") if user.roles else ["user"],
        ),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == payload.username).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="User is inactive")

    session_id = store.create_session(user.id, payload.device_id)
    token_version = store.get_token_version(user.id)
    access_token = create_access_token(user.id, session_id, token_version)
    refresh_token = create_refresh_token(user.id, session_id, token_version)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=3600,
        user=UserOut(
            id=user.id,
            username=user.username,
            email=user.email,
            is_active=user.is_active,
            roles=user.roles.split(",") if user.roles else ["user"],
        ),
    )


@router.post("/logout", response_model=LogoutResponse)
def logout(request: LogoutRequest, db: Session = Depends(get_db)):
    payload = extract_token_from_header(
        f"Bearer {request.token}"
    )
    if payload:
        store.revoke_session(payload.get("sid", ""))
    return LogoutResponse(success=True, message="logged_out")


@router.post("/revoke-all", response_model=RevokeAllResponse)
def revoke_all(request: RevokeAllRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == request.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    count = store.revoke_all_sessions(request.user_id)
    return RevokeAllResponse(success=True, sessions_revoked=count)


@router.post("/verify", response_model=VerifyTokenResponse)
def verify_token(request: VerifyTokenRequest):
    payload = extract_token_from_header(f"Bearer {request.token}")
    if not payload:
        return VerifyTokenResponse(valid=False, reason="invalid_token_format")

    decoded = decode_token(request.token)
    if not decoded:
        return VerifyTokenResponse(valid=False, reason="token_invalid_or_expired")

    user_id = decoded.get("sub", "")
    session_id = decoded.get("sid", "")
    token_version = decoded.get("ver", 0)

    stored_version = store.get_token_version(user_id)
    if stored_version != token_version:
        return VerifyTokenResponse(valid=False, reason="token_revoked")

    if not store.is_session_active(session_id):
        return VerifyTokenResponse(valid=False, reason="session_not_found")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user or not user.is_active:
            return VerifyTokenResponse(valid=False, reason="user_inactive")
        roles = user.roles.split(",") if user.roles else ["user"]
        return VerifyTokenResponse(
            valid=True,
            user_id=user.id,
            username=user.username,
            email=user.email,
            roles=roles,
            session_id=session_id,
            expires_at=int(decoded.get("exp", 0)),
        )
    finally:
        db.close()


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return UserOut(
        id=current_user.id,
        username=current_user.username,
        email=current_user.email,
        is_active=current_user.is_active,
        roles=current_user.roles.split(",") if current_user.roles else ["user"],
    )
import logging
import threading
import time

from concurrent import futures

import grpc

from .rpc.auth_pb2 import (
    VerifyTokenResponse,
    LogoutResponse,
    RevokeResponse,
    GetUserResponse,
)
from .rpc.auth_pb2_grpc import AuthServiceServicer, add_AuthServiceServicer_to_server
from .session_store import store
from .security import decode_token, verify_password
from .database import SessionLocal
from .models import User

logger = logging.getLogger("erp.auth.grpc")


class AuthServicer(AuthServiceServicer):
    def VerifyToken(self, request, context):
        token = request.token
        payload = decode_token(token)
        if not payload:
            return VerifyTokenResponse(
                valid=False, reason="token_invalid_or_expired"
            )

        user_id = payload.get("sub", "")
        session_id = payload.get("sid", "")
        token_version = payload.get("ver", 0)

        if not user_id or not session_id:
            return VerifyTokenResponse(
                valid=False, reason="missing_session_info"
            )

        stored_version = store.get_token_version(user_id)
        if stored_version != token_version:
            return VerifyTokenResponse(
                valid=False, reason="token_revoked"
            )

        session = store.get_session(session_id)
        if not session:
            return VerifyTokenResponse(
                valid=False, reason="session_not_found"
            )

        db = SessionLocal()
        try:
            user = db.query(User).filter(User.id == user_id).first()
            if not user or not user.is_active:
                return VerifyTokenResponse(
                    valid=False, reason="user_inactive"
                )
            roles = user.roles.split(",") if user.roles else ["user"]
            return VerifyTokenResponse(
                valid=True,
                user_id=user.id,
                username=user.username,
                email=user.email,
                roles=roles,
                session_id=session_id,
                expires_at=int(payload.get("exp", 0)),
            )
        finally:
            db.close()

    def Logout(self, request, context):
        token = request.token
        payload = decode_token(token)
        if not payload:
            return LogoutResponse(success=False, message="invalid_token")

        session_id = payload.get("sid", "")
        user_id = payload.get("sub", "")

        if session_id:
            store.revoke_session(session_id)

        return LogoutResponse(
            success=True, message="logged_out_successfully"
        )

    def RevokeAllSessions(self, request, context):
        user_id = request.user_id
        if not user_id:
            return RevokeResponse(success=False, sessions_revoked=0)

        count = store.revoke_all_sessions(user_id)
        return RevokeResponse(success=True, sessions_revoked=count)

    def GetUser(self, request, context):
        user_id = request.user_id
        if not user_id:
            return GetUserResponse(found=False)

        db = SessionLocal()
        try:
            user = db.query(User).filter(User.id == user_id).first()
            if not user:
                return GetUserResponse(found=False)
            roles = user.roles.split(",") if user.roles else ["user"]
            return GetUserResponse(
                found=True,
                user_id=user.id,
                username=user.username,
                email=user.email,
                is_active=user.is_active,
                roles=roles,
            )
        finally:
            db.close()


def start_grpc_server():
    from .config import GRPC_HOST, GRPC_PORT

    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=10),
        options=[
            ("grpc.max_send_message_length", 10 * 1024 * 1024),
            ("grpc.max_receive_message_length", 10 * 1024 * 1024),
        ],
    )
    add_AuthServiceServicer_to_server(AuthServicer(), server)
    server.add_insecure_port(f"{GRPC_HOST}:{GRPC_PORT}")
    server.start()
    logger.info("gRPC Auth server started on %s:%d", GRPC_HOST, GRPC_PORT)
    return server
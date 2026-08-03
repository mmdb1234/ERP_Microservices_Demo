import logging
from typing import Optional

import grpc

from .rpc.auth_pb2 import VerifyTokenRequest
from .rpc.auth_pb2_grpc import AuthServiceStub

logger = logging.getLogger("erp.gateway.auth")


class AuthClient:
    def __init__(self, host: str = "auth-service", port: int = 50051):
        self._host = host
        self._port = port
        self._channel: Optional[grpc.Channel] = None
        self._stub: Optional[AuthServiceStub] = None
        self._connect()

    def _connect(self) -> None:
        target = f"{self._host}:{self._port}"
        self._channel = grpc.insecure_channel(target)
        self._stub = AuthServiceStub(self._channel)
        logger.info("Auth gRPC client connected to %s", target)

    def _ensure_connection(self) -> None:
        if self._channel is None or self._channel._state.name != "READY":
            self._connect()

    def verify_token(self, token: str) -> dict:
        self._ensure_connection()
        try:
            resp = self._stub.VerifyToken(VerifyTokenRequest(token=token))
            return {
                "valid": resp.valid,
                "user_id": resp.user_id,
                "username": resp.username,
                "email": resp.email,
                "roles": list(resp.roles),
                "session_id": resp.session_id,
                "expires_at": resp.expires_at,
                "reason": resp.reason,
            }
        except grpc.RpcError as e:
            logger.error("Auth gRPC error: %s", e.code())
            return {"valid": False, "reason": "auth_service_unavailable"}

    def close(self) -> None:
        if self._channel:
            self._channel.close()
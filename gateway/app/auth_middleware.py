import logging
from typing import Callable

from fastapi import Request, HTTPException
from fastapi.responses import Response

from .auth_client import AuthClient

logger = logging.getLogger("erp.gateway.middleware")

PUBLIC_PATHS = {
    "/docs",
    "/openapi.json",
    "/health",
    "/auth/verify",
    "/auth/login",
    "/auth/register",
}

PUBLIC_PREFIXES = {
    "/docs/",
}

auth_client = AuthClient()


def auth_middleware(request: Request, call_next: Callable) -> Response:
    path = request.url.path

    if path in PUBLIC_PATHS:
        return call_next(request)

    if any(path.startswith(prefix) for prefix in PUBLIC_PREFIXES):
        return call_next(request)

    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")

    token = auth_header.split(" ", 1)[1]
    result = auth_client.verify_token(token)

    if not result.get("valid", False):
        reason = result.get("reason", "invalid_token")
        raise HTTPException(
            status_code=401,
            detail=f"Token validation failed: {reason}",
        )

    request.headers.__dict__["_list"].append(
        (b"x-user-id", result["user_id"].encode())
    )
    request.headers.__dict__["_list"].append(
        (b"x-username", result["username"].encode())
    )
    request.headers.__dict__["_list"].append(
        (b"x-user-roles", ",".join(result.get("roles", [])).encode())
    )

    logger.info(
        "Auth verified: user=%s path=%s",
        result.get("user_id"),
        path,
    )

    return call_next(request)
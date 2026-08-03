import json
import time
import uuid
import redis

from .config import (
    REDIS_HOST,
    REDIS_PORT,
    REDIS_DB,
    REDIS_PASSWORD,
    SESSION_CLEANUP_INTERVAL,
    TOKEN_VERSION_TTL,
    SESSION_TTL,
)


class SessionStore:
    def __init__(self):
        self._redis = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            db=REDIS_DB,
            password=REDIS_PASSWORD or None,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
            health_check_interval=30,
        )
        self._cleanup_running = False

    def _key(self, prefix: str, *parts: str) -> str:
        return "auth:" + prefix + ":" + ":".join(parts)

    def ping(self) -> bool:
        try:
            return self._redis.ping()
        except Exception:
            return False

    def get_token_version(self, user_id: str) -> int:
        key = self._key("token_version", user_id)
        val = self._redis.get(key)
        return int(val) if val else 0

    def increment_token_version(self, user_id: str) -> int:
        key = self._key("token_version", user_id)
        version = self._redis.incr(key)
        self._redis.expire(key, TOKEN_VERSION_TTL)
        return version

    def set_token_version(self, user_id: str, version: int) -> None:
        key = self._key("token_version", user_id)
        self._redis.set(key, version, ex=TOKEN_VERSION_TTL)

    def create_session(self, user_id: str, device_id: str) -> str:
        session_id = str(uuid.uuid4())
        now = int(time.time())
        session_data = {
            "session_id": session_id,
            "user_id": user_id,
            "device_id": device_id,
            "created_at": now,
            "expires_at": now + SESSION_TTL,
            "active": True,
        }
        pipe = self._redis.pipeline()
        pipe.hset(self._key("session", session_id), mapping=session_data)
        pipe.expire(self._key("session", session_id), SESSION_TTL)
        pipe.sadd(self._key("user_sessions", user_id), session_id)
        pipe.expire(self._key("user_sessions", user_id), SESSION_TTL)
        pipe.execute()
        return session_id

    def get_session(self, session_id: str) -> dict | None:
        data = self._redis.hgetall(self._key("session", session_id))
        if not data:
            return None
        if not data.get("active", "false") == "true":
            return None
        expires_at = int(data.get("expires_at", "0"))
        if expires_at and expires_at < int(time.time()):
            return None
        return data

    def revoke_session(self, session_id: str) -> bool:
        key = self._key("session", session_id)
        data = self._redis.hgetall(key)
        if not data:
            return False
        self._redis.hset(key, "active", "false")
        user_id = data.get("user_id", "")
        if user_id:
            self._redis.srem(self._key("user_sessions", user_id), session_id)
        return True

    def revoke_all_sessions(self, user_id: str) -> int:
        session_ids = self._redis.smembers(self._key("user_sessions", user_id))
        count = 0
        for sid in session_ids:
            if self.revoke_session(sid):
                count += 1
        self.increment_token_version(user_id)
        return count

    def is_session_active(self, session_id: str) -> bool:
        return self.get_session(session_id) is not None

    def cleanup_expired(self) -> int:
        now = int(time.time())
        cursor = 0
        total = 0
        while True:
            cursor, keys = self._redis.scan(
                cursor=cursor, match=self._key("session", "*"), count=100
            )
            for key in keys:
                data = self._redis.hgetall(key)
                if not data:
                    continue
                expires_at = int(data.get("expires_at", "0"))
                if expires_at and expires_at < now:
                    self._redis.hset(key, "active", "false")
                    total += 1
            if cursor == 0:
                break
        return total

    def start_cleanup_loop(self) -> None:
        import threading

        def _loop():
            self._cleanup_running = True
            while self._cleanup_running:
                try:
                    self.cleanup_expired()
                except Exception:
                    pass
                time.sleep(SESSION_CLEANUP_INTERVAL)

        t = threading.Thread(target=_loop, daemon=True)
        t.start()

    def stop_cleanup_loop(self) -> None:
        self._cleanup_running = False

    def close(self) -> None:
        self._redis.close()


store = SessionStore()
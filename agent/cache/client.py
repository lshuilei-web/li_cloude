"""Redis cache client for chat session and message reads."""

from __future__ import annotations

import json
from typing import Any

from redis import Redis

from agent.config import Settings

SESSIONS_LIST_KEY = "chat:sessions:list"


def session_messages_key(session_id: str) -> str:
    return f"chat:session:{session_id}:messages"


def create_redis_client(settings: Settings) -> Redis:
    if settings.redis_url:
        return Redis.from_url(settings.redis_url, decode_responses=True)

    return Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        decode_responses=True,
        username=settings.redis_username or "default",
        password=settings.redis_password,
    )


class RedisCache:
    def __init__(self, settings: Settings) -> None:
        self._client = create_redis_client(settings)

    def ping(self) -> bool:
        return bool(self._client.ping())

    def get_json(self, key: str) -> Any | None:
        raw = self._client.get(key)
        if raw is None:
            return None
        return json.loads(raw)

    def set_json(self, key: str, value: Any, ttl: int) -> None:
        self._client.setex(key, ttl, json.dumps(value, ensure_ascii=False))

    def delete(self, *keys: str) -> None:
        if keys:
            self._client.delete(*keys)

    def delete_session_cache(self, session_id: str) -> None:
        self.delete(session_messages_key(session_id))

    def delete_sessions_list(self) -> None:
        self.delete(SESSIONS_LIST_KEY)

    def invalidate_session_writes(self, session_id: str) -> None:
        self.delete_session_cache(session_id)
        self.delete_sessions_list()

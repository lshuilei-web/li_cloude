"""Repository for chat session and message persistence."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession, sessionmaker

from cache import RedisCache, SESSIONS_LIST_KEY, session_messages_key
from db.models import Base, Message, Session, create_engine_from_url, utcnow


@dataclass(frozen=True)
class SessionRecord:
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class MessageRecord:
    id: str
    role: str
    content: str
    created_at: datetime


class ChatRepository:
    def __init__(
        self,
        database_url: str,
        cache: RedisCache,
        *,
        sessions_ttl: int = 60,
        messages_ttl: int = 300,
    ) -> None:
        self._engine = create_engine_from_url(database_url)
        self._session_factory = sessionmaker(bind=self._engine, expire_on_commit=False)
        self._cache = cache
        self._sessions_ttl = sessions_ttl
        self._messages_ttl = messages_ttl

    def init_db(self) -> None:
        Base.metadata.create_all(self._engine)

    def create_session(self, session_id: uuid.UUID | None = None) -> str:
        sid = session_id or uuid.uuid4()
        with self._orm_session() as db:
            record = Session(id=sid, title="新对话")
            db.add(record)
            db.commit()
        self._cache.delete_sessions_list()
        return str(sid)

    def list_sessions(self, limit: int = 50) -> list[SessionRecord]:
        cached = self._cache.get_json(SESSIONS_LIST_KEY)
        if cached is not None:
            return [self._session_record_from_dict(item) for item in cached]

        with self._orm_session() as db:
            rows = db.scalars(
                select(Session).order_by(Session.updated_at.desc()).limit(limit)
            ).all()
            records = [self._to_session_record(row) for row in rows]

        self._cache.set_json(
            SESSIONS_LIST_KEY,
            [self._session_record_to_dict(record) for record in records],
            self._sessions_ttl,
        )
        return records

    def get_messages(self, session_id: str) -> list[MessageRecord]:
        cache_key = session_messages_key(session_id)
        cached = self._cache.get_json(cache_key)
        if cached is not None:
            return [self._message_record_from_dict(item) for item in cached]

        sid = uuid.UUID(session_id)
        with self._orm_session() as db:
            rows = db.scalars(
                select(Message)
                .where(Message.session_id == sid)
                .order_by(Message.created_at.asc())
            ).all()
            records = [self._to_message_record(row) for row in rows]

        self._cache.set_json(
            cache_key,
            [self._message_record_to_dict(record) for record in records],
            self._messages_ttl,
        )
        return records

    def session_exists(self, session_id: str) -> bool:
        sid = uuid.UUID(session_id)
        with self._orm_session() as db:
            return db.get(Session, sid) is not None

    def add_message(self, session_id: str, role: str, content: str) -> str:
        sid = uuid.UUID(session_id)
        msg_id = uuid.uuid4()
        now = utcnow()
        with self._orm_session() as db:
            session = db.get(Session, sid)
            if session is None:
                raise ValueError(f"Session not found: {session_id}")
            db.add(Message(id=msg_id, session_id=sid, role=role, content=content))
            session.updated_at = now
            db.commit()
        self._cache.invalidate_session_writes(session_id)
        return str(msg_id)

    def count_user_messages(self, session_id: str) -> int:
        sid = uuid.UUID(session_id)
        with self._orm_session() as db:
            return db.scalar(
                select(func.count())
                .select_from(Message)
                .where(Message.session_id == sid, Message.role == "user")
            ) or 0

    def update_session_title(self, session_id: str, title: str) -> None:
        sid = uuid.UUID(session_id)
        trimmed = title.strip()[:30] or "新对话"
        with self._orm_session() as db:
            session = db.get(Session, sid)
            if session is None:
                raise ValueError(f"Session not found: {session_id}")
            session.title = trimmed
            session.updated_at = utcnow()
            db.commit()
        self._cache.delete_sessions_list()

    def delete_session(self, session_id: str) -> bool:
        sid = uuid.UUID(session_id)
        with self._orm_session() as db:
            session = db.get(Session, sid)
            if session is None:
                return False
            db.delete(session)
            db.commit()
        self._cache.invalidate_session_writes(session_id)
        return True

    def _orm_session(self) -> OrmSession:
        return self._session_factory()

    @staticmethod
    def _to_session_record(row: Session) -> SessionRecord:
        return SessionRecord(
            id=str(row.id),
            title=row.title,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    @staticmethod
    def _to_message_record(row: Message) -> MessageRecord:
        return MessageRecord(
            id=str(row.id),
            role=row.role,
            content=row.content,
            created_at=row.created_at,
        )

    @staticmethod
    def _session_record_to_dict(record: SessionRecord) -> dict[str, str]:
        data = asdict(record)
        data["created_at"] = record.created_at.isoformat()
        data["updated_at"] = record.updated_at.isoformat()
        return data

    @staticmethod
    def _message_record_to_dict(record: MessageRecord) -> dict[str, str]:
        data = asdict(record)
        data["created_at"] = record.created_at.isoformat()
        return data

    @staticmethod
    def _session_record_from_dict(data: dict[str, str]) -> SessionRecord:
        return SessionRecord(
            id=data["id"],
            title=data["title"],
            created_at=datetime.fromisoformat(data["created_at"]),
            updated_at=datetime.fromisoformat(data["updated_at"]),
        )

    @staticmethod
    def _message_record_from_dict(data: dict[str, str]) -> MessageRecord:
        return MessageRecord(
            id=data["id"],
            role=data["role"],
            content=data["content"],
            created_at=datetime.fromisoformat(data["created_at"]),
        )

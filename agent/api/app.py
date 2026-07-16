import json
from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.postgres import PostgresSaver
from openai import APIError
from pydantic import BaseModel, Field

from agent import build_agent, get_settings
from agent.converter import file_to_markdown
from agent.workspace_paths import ensure_workspace_dirs
from cache import RedisCache
from db import ChatRepository

ALLOWED_UPLOAD_SUFFIXES = {
    ".pdf", ".docx", ".doc", ".pptx", ".ppt", ".xlsx", ".xls",
    ".txt", ".md", ".csv", ".json", ".xml", ".html", ".htm", ".epub", ".zip",
}

_cancelled_threads: set[str] = set()
_active_stream_threads: set[str] = set()
_cancelled_threads_lock = Lock()


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="用户消息")
    thread_id: str | None = Field(default=None, description="会话 ID，不传则创建新会话")


class ChatResponse(BaseModel):
    reply: str
    thread_id: str


class SessionResponse(BaseModel):
    thread_id: str


class CancelResponse(BaseModel):
    cancelled: bool
    thread_id: str


class SessionItem(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class MessageItem(BaseModel):
    id: str
    role: str
    content: str
    created_at: datetime


class UploadResponse(BaseModel):
    filename: str
    path: str
    size: int


class FileItem(BaseModel):
    name: str
    path: str
    size: int


def _thread_config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def _mark_thread_active(thread_id: str) -> None:
    with _cancelled_threads_lock:
        _active_stream_threads.add(thread_id)
        _cancelled_threads.discard(thread_id)


def _mark_thread_inactive(thread_id: str) -> None:
    with _cancelled_threads_lock:
        _active_stream_threads.discard(thread_id)
        _cancelled_threads.discard(thread_id)


def _request_thread_cancel(thread_id: str) -> bool:
    with _cancelled_threads_lock:
        if thread_id not in _active_stream_threads:
            return False
        _cancelled_threads.add(thread_id)
        return True


def _clear_thread_cancel(thread_id: str) -> None:
    with _cancelled_threads_lock:
        _cancelled_threads.discard(thread_id)


def _is_thread_cancelled(thread_id: str) -> bool:
    with _cancelled_threads_lock:
        return thread_id in _cancelled_threads


def _extract_reply(result: dict) -> str:
    messages = result.get("messages", [])
    if not messages:
        return ""
    last = messages[-1]
    if isinstance(last, AIMessage):
        return last.content or ""
    return getattr(last, "content", "") or ""


def _resolve_thread_id(repo: ChatRepository, thread_id: str | None) -> str:
    if thread_id:
        if not repo.session_exists(thread_id):
            raise HTTPException(status_code=404, detail="会话不存在")
        return thread_id
    return repo.create_session()


def _persist_user_message(repo: ChatRepository, thread_id: str, content: str) -> None:
    is_first = repo.count_user_messages(thread_id) == 0
    repo.add_message(thread_id, "user", content)
    if is_first:
        repo.update_session_title(thread_id, content)


def _persist_assistant_message(repo: ChatRepository, thread_id: str, content: str) -> None:
    if content.strip():
        repo.add_message(thread_id, "assistant", content)


def _validate_upload_suffix(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_UPLOAD_SUFFIXES:
        raise HTTPException(status_code=400, detail=f"不支持的文件类型: {suffix}")
    return suffix


async def _save_upload_files(
    workspace_dir: str,
    files: list[UploadFile],
) -> list[tuple[str, str]]:
    if not files:
        return []

    uploads = ensure_workspace_dirs(workspace_dir)["uploads"]
    saved: list[tuple[str, str]] = []

    for upload in files:
        if not upload.filename:
            raise HTTPException(status_code=400, detail="文件名不能为空")
        _validate_upload_suffix(upload.filename)

        safe_name = Path(upload.filename).name
        content = await upload.read()
        if not content:
            raise HTTPException(status_code=400, detail=f"文件内容为空: {safe_name}")

        save_path = uploads / safe_name
        save_path.write_bytes(content)
        saved.append((safe_name, f"uploads/{safe_name}"))

    return saved


def _build_message_with_attachments(
    user_message: str,
    attachments: list[tuple[str, str]],
) -> str:
    text = user_message.strip() or "请分析以下附件。"
    if not attachments:
        return text

    sections = [text, "\n\n---\n以下为附件内容（已解析为 Markdown）：\n"]
    for filename, markdown in attachments:
        sections.append(f"\n### 文件: {filename}\n\n{markdown}\n")
    return "".join(sections)


def _build_user_display_content(message: str, filenames: list[str]) -> str:
    text = message.strip() or "请分析附件"
    if not filenames:
        return text
    attachment_label = "\n\n📎 " + ", ".join(filenames)
    return text + attachment_label


def _agent_event_stream(
    agent,
    agent_message: str,
    thread_id: str,
    repo: ChatRepository,
    user_display_content: str,
) -> Iterator[str]:
    _persist_user_message(repo, thread_id, user_display_content)

    yield f"data: {json.dumps({'type': 'start', 'thread_id': thread_id}, ensure_ascii=False)}\n\n"

    assistant_parts: list[str] = []
    assistant_persisted = False

    def persist_partial() -> None:
        nonlocal assistant_persisted
        if assistant_persisted:
            return
        partial = "".join(assistant_parts)
        if partial.strip():
            _persist_assistant_message(repo, thread_id, partial)
        assistant_persisted = True

    try:
        for mode, data in agent.stream(
            {"messages": [HumanMessage(content=agent_message)]},
            config=_thread_config(thread_id),
            stream_mode=["messages", "updates"],
        ):
            if _is_thread_cancelled(thread_id):
                persist_partial()
                _mark_thread_inactive(thread_id)
                yield f"data: {json.dumps({'type': 'cancelled', 'thread_id': thread_id}, ensure_ascii=False)}\n\n"
                return

            if mode == "updates":
                if "tools" in data:
                    yield f"data: {json.dumps({'type': 'tool', 'status': 'running'}, ensure_ascii=False)}\n\n"
                continue

            if mode == "messages":
                chunk, metadata = data
                if metadata.get("langgraph_node") != "agent":
                    continue
                token = chunk.content
                if not token or not isinstance(token, str):
                    continue
                assistant_parts.append(token)
                payload = {"type": "token", "content": token}
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

        persist_partial()
        _mark_thread_inactive(thread_id)
        yield f"data: {json.dumps({'type': 'done', 'thread_id': thread_id}, ensure_ascii=False)}\n\n"
    except GeneratorExit:
        persist_partial()
        _mark_thread_inactive(thread_id)
        raise
    except APIError as exc:
        persist_partial()
        _mark_thread_inactive(thread_id)
        payload = {"type": "error", "detail": f"模型调用失败: {exc}"}
        yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
    except Exception:
        persist_partial()
        _mark_thread_inactive(thread_id)
        raise


def _streaming_response(event_stream: Iterator[str]) -> StreamingResponse:
    return StreamingResponse(
        event_stream,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    ensure_workspace_dirs(settings.workspace_dir)

    cache = RedisCache(settings)
    if not cache.ping():
        raise RuntimeError("无法连接 Redis，请检查 REDIS_URL")

    repo = ChatRepository(
        settings.database_url,
        cache,
        sessions_ttl=settings.redis_sessions_ttl,
        messages_ttl=settings.redis_messages_ttl,
    )
    repo.init_db()

    with PostgresSaver.from_conn_string(settings.database_url) as checkpointer:
        checkpointer.setup()
        app.state.settings = settings
        app.state.cache = cache
        app.state.repo = repo
        app.state.checkpointer = checkpointer
        app.state.agent = build_agent(settings, checkpointer)
        yield


app = FastAPI(
    title="LangGraph Agent API",
    description="本地 Agent 服务：多轮对话、文件上传、文档分析",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    settings = app.state.settings
    cache: RedisCache = app.state.cache
    return {
        "status": "ok",
        "model": settings.model_name,
        "workspace": settings.workspace_dir,
        "redis": "ok" if cache.ping() else "error",
    }


@app.get("/sessions", response_model=list[SessionItem])
def list_sessions() -> list[SessionItem]:
    repo: ChatRepository = app.state.repo
    records = repo.list_sessions()
    return [
        SessionItem(
            id=record.id,
            title=record.title,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )
        for record in records
    ]


@app.post("/sessions", response_model=SessionResponse)
def create_session() -> SessionResponse:
    repo: ChatRepository = app.state.repo
    thread_id = repo.create_session()
    return SessionResponse(thread_id=thread_id)


@app.post("/sessions/{thread_id}/cancel", response_model=CancelResponse)
def cancel_session(thread_id: str) -> CancelResponse:
    repo: ChatRepository = app.state.repo
    if not repo.session_exists(thread_id):
        raise HTTPException(status_code=404, detail="会话不存在")
    cancelled = _request_thread_cancel(thread_id)
    return CancelResponse(cancelled=cancelled, thread_id=thread_id)


@app.get("/sessions/{thread_id}/messages", response_model=list[MessageItem])
def get_session_messages(thread_id: str) -> list[MessageItem]:
    repo: ChatRepository = app.state.repo
    if not repo.session_exists(thread_id):
        raise HTTPException(status_code=404, detail="会话不存在")
    records = repo.get_messages(thread_id)
    return [
        MessageItem(
            id=record.id,
            role=record.role,
            content=record.content,
            created_at=record.created_at,
        )
        for record in records
    ]


@app.delete("/sessions/{thread_id}")
def delete_session(thread_id: str) -> dict[str, bool]:
    repo: ChatRepository = app.state.repo
    deleted = repo.delete_session(thread_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"deleted": True}


@app.get("/files", response_model=list[FileItem])
def list_uploaded_files() -> list[FileItem]:
    settings = app.state.settings
    uploads = ensure_workspace_dirs(settings.workspace_dir)["uploads"]
    items: list[FileItem] = []
    for path in sorted(uploads.iterdir()):
        if path.is_file() and path.name != ".gitkeep":
            items.append(
                FileItem(
                    name=path.name,
                    path=f"uploads/{path.name}",
                    size=path.stat().st_size,
                )
            )
    return items


@app.post("/upload", response_model=UploadResponse)
async def upload_file(file: UploadFile = File(...)) -> UploadResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in ALLOWED_UPLOAD_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型: {suffix}",
        )

    settings = app.state.settings
    uploads = ensure_workspace_dirs(settings.workspace_dir)["uploads"]
    safe_name = Path(file.filename).name
    save_path = uploads / safe_name

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="文件内容为空")

    save_path.write_bytes(content)
    return UploadResponse(
        filename=safe_name,
        path=f"uploads/{safe_name}",
        size=len(content),
    )


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    repo: ChatRepository = app.state.repo
    thread_id = _resolve_thread_id(repo, req.thread_id)
    agent = app.state.agent

    _persist_user_message(repo, thread_id, req.message)

    try:
        result = agent.invoke(
            {"messages": [HumanMessage(content=req.message)]},
            config=_thread_config(thread_id),
        )
        reply = _extract_reply(result)
        _persist_assistant_message(repo, thread_id, reply)
        return ChatResponse(reply=reply, thread_id=thread_id)
    except APIError as exc:
        raise HTTPException(status_code=502, detail=f"模型调用失败: {exc}") from exc


@app.post("/chat/stream")
def chat_stream(req: ChatRequest) -> StreamingResponse:
    repo: ChatRepository = app.state.repo
    thread_id = _resolve_thread_id(repo, req.thread_id)
    agent = app.state.agent
    _mark_thread_active(thread_id)
    return _streaming_response(
        _agent_event_stream(agent, req.message, thread_id, repo, req.message)
    )


@app.post("/chat/stream-with-files")
async def chat_stream_with_files(
    message: str = Form(""),
    thread_id: str | None = Form(default=None),
    files: list[UploadFile] = File(default=[]),
) -> StreamingResponse:
    if not message.strip() and not files:
        raise HTTPException(status_code=400, detail="消息和文件不能同时为空")

    repo: ChatRepository = app.state.repo
    resolved_thread_id = _resolve_thread_id(repo, thread_id)
    settings = app.state.settings
    agent = app.state.agent

    saved_files = await _save_upload_files(settings.workspace_dir, files)

    attachments: list[tuple[str, str]] = []
    for filename, relative_path in saved_files:
        try:
            markdown = file_to_markdown(settings.workspace_dir, relative_path)
            attachments.append((filename, markdown))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    agent_message = _build_message_with_attachments(message, attachments)
    filenames = [name for name, _ in saved_files]
    user_display = _build_user_display_content(message, filenames)
    _mark_thread_active(resolved_thread_id)

    def event_stream() -> Iterator[str]:
        if saved_files:
            payload = {
                "type": "files",
                "filenames": filenames,
            }
            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
        yield from _agent_event_stream(
            agent,
            agent_message,
            resolved_thread_id,
            repo,
            user_display,
        )

    return _streaming_response(event_stream())

import os
from dataclasses import dataclass

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

from agent.workspace_paths import ensure_workspace_dirs


@dataclass(frozen=True)
class Settings:
    model_name: str
    api_key: str
    base_url: str | None
    firecrawl_api_key: str
    workspace_dir: str
    thread_id: str | None
    database_url: str
    redis_url: str | None
    redis_host: str | None
    redis_port: int | None
    redis_username: str | None
    redis_password: str | None
    redis_sessions_ttl: int
    redis_messages_ttl: int


def get_settings() -> Settings:
    load_dotenv()

    model_name = os.getenv("MODEL_NAME")
    api_key = os.getenv("OPEN_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not model_name:
        raise ValueError("请在 .env 中设置 MODEL_NAME")
    if not api_key:
        raise ValueError("请在 .env 中设置 OPEN_API_KEY 或 OPENAI_API_KEY")

    firecrawl_api_key = os.getenv("FIRECRAWL_API_KEY")
    if not firecrawl_api_key:
        raise ValueError("请在 .env 中设置 FIRECRAWL_API_KEY")

    base_url = os.getenv("OPENAI_BASE_URL")
    if not base_url and "qwen" in model_name.lower():
        base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    workspace_dir = os.getenv("WORKSPACE_DIR", "workspace")
    ensure_workspace_dirs(workspace_dir)

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise ValueError("请在 .env 中设置 DATABASE_URL")

    redis_url = os.getenv("REDIS_URL")
    redis_host = os.getenv("REDIS_HOST")
    redis_port_raw = os.getenv("REDIS_PORT")
    redis_port = int(redis_port_raw) if redis_port_raw else None
    redis_username = os.getenv("REDIS_USERNAME", "default")
    redis_password = os.getenv("REDIS_PASSWORD")

    if not redis_url and not (redis_host and redis_port is not None and redis_password):
        raise ValueError("请在 .env 中设置 REDIS_URL，或 REDIS_HOST/REDIS_PORT/REDIS_PASSWORD")

    return Settings(
        model_name=model_name,
        api_key=api_key,
        base_url=base_url,
        firecrawl_api_key=firecrawl_api_key,
        workspace_dir=workspace_dir,
        thread_id=os.getenv("THREAD_ID"),
        database_url=database_url,
        redis_url=redis_url,
        redis_host=redis_host,
        redis_port=redis_port,
        redis_username=redis_username,
        redis_password=redis_password,
        redis_sessions_ttl=int(os.getenv("REDIS_SESSIONS_TTL", "60")),
        redis_messages_ttl=int(os.getenv("REDIS_MESSAGES_TTL", "300")),
    )


def create_model(settings: Settings) -> ChatOpenAI:
    kwargs: dict = {
        "model": settings.model_name,
        "api_key": settings.api_key,
        "temperature": 0.2,
    }
    if settings.base_url:
        kwargs["base_url"] = settings.base_url
    return ChatOpenAI(**kwargs)

from functools import lru_cache
from pathlib import Path

from markitdown import MarkItDown

from agent.workspace_paths import (
    SUPPORTED_EXTENSIONS,
    ensure_workspace_dirs,
    is_convertible,
    normalize_workspace_relative_path,
    resolve_workspace_path,
)

TEXT_EXTENSIONS = {
    ".txt", ".md", ".py", ".json", ".csv", ".xml", ".html", ".htm", ".yaml", ".yml",
}

DEFAULT_MAX_CHARS = 12000


@lru_cache(maxsize=1)
def get_converter() -> MarkItDown:
    return MarkItDown(enable_plugins=False)


def _cache_path(workspace_dir: str, source_file: Path) -> Path:
    dirs = ensure_workspace_dirs(workspace_dir)
    relative = source_file.relative_to(dirs["root"])
    cache_file = dirs["cache"] / relative.with_suffix(relative.suffix + ".md")
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    return cache_file


def convert_file_to_markdown(workspace_dir: str, file_path: str, *, use_cache: bool = True) -> str:
    relative = normalize_workspace_relative_path(workspace_dir, file_path)
    source = resolve_workspace_path(workspace_dir, relative)
    if not is_convertible(source):
        raise ValueError(
            f"不支持的文件类型: {source.suffix}. "
            f"支持: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )

    cache_file = _cache_path(workspace_dir, source)
    if use_cache and cache_file.exists() and cache_file.stat().st_mtime >= source.stat().st_mtime:
        return cache_file.read_text(encoding="utf-8")

    result = get_converter().convert_local(str(source))
    markdown = (result.text_content or "").strip()
    if not markdown:
        raise ValueError(f"未能从文件中提取内容: {file_path}")

    cache_file.write_text(markdown, encoding="utf-8")
    return markdown


def file_to_markdown(
    workspace_dir: str,
    file_path: str,
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> str:
    """读取 workspace 内文件并转为 Markdown 文本（含纯文本直接读取）。"""
    relative = normalize_workspace_relative_path(workspace_dir, file_path)
    source = resolve_workspace_path(workspace_dir, relative)
    suffix = source.suffix.lower()

    if suffix in TEXT_EXTENSIONS:
        markdown = source.read_text(encoding="utf-8")
    elif is_convertible(source):
        markdown = convert_file_to_markdown(workspace_dir, relative)
    else:
        raise ValueError(
            f"不支持的文件类型: {suffix}. "
            f"支持: {', '.join(sorted(SUPPORTED_EXTENSIONS | TEXT_EXTENSIONS))}"
        )

    if len(markdown) > max_chars:
        return (
            markdown[:max_chars]
            + f"\n\n...[内容已截断，原文共 {len(markdown)} 字符，如需更多细节可指定章节或关键词]..."
        )
    return markdown

from pathlib import Path

SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".doc",
    ".pptx",
    ".ppt",
    ".xlsx",
    ".xls",
    ".html",
    ".htm",
    ".csv",
    ".json",
    ".xml",
    ".epub",
    ".zip",
    ".msg",
    ".ipynb",
}


def ensure_workspace_dirs(workspace_dir: str) -> dict[str, Path]:
    root = Path(workspace_dir).resolve()
    uploads = root / "uploads"
    cache = root / "cache"
    for path in (root, uploads, cache):
        path.mkdir(parents=True, exist_ok=True)
    return {"root": root, "uploads": uploads, "cache": cache}


def normalize_workspace_relative_path(workspace_dir: str, file_path: str) -> str:
    root = Path(workspace_dir).resolve()
    cleaned = file_path.strip().replace("\\", "/")

    if not cleaned:
        raise ValueError("文件路径不能为空")

    candidate = Path(cleaned)
    if candidate.is_absolute():
        relative = candidate.resolve().relative_to(root)
        return relative.as_posix()

    root_name = root.name
    if cleaned.startswith(f"{root_name}/"):
        cleaned = cleaned[len(root_name) + 1 :]

    resolved = (root / cleaned).resolve()
    relative = resolved.relative_to(root)
    return relative.as_posix()


def resolve_workspace_path(workspace_dir: str, file_path: str) -> Path:
    root = Path(workspace_dir).resolve()
    relative = normalize_workspace_relative_path(workspace_dir, file_path)
    candidate = (root / relative).resolve()
    if not str(candidate).startswith(str(root)):
        raise ValueError("文件路径必须位于 workspace 工作区内")
    if not candidate.exists():
        raise FileNotFoundError(f"文件不存在: {relative}")
    if not candidate.is_file():
        raise ValueError(f"不是文件: {relative}")
    return candidate


def is_convertible(file_path: Path) -> bool:
    return file_path.suffix.lower() in SUPPORTED_EXTENSIONS

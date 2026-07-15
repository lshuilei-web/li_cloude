from datetime import datetime, timezone, timedelta

from langchain_community.agent_toolkits import FileManagementToolkit
from langchain_core.tools import tool
from langchain_firecrawl import FirecrawlScrape, FirecrawlSearch

from agent.config import Settings
from agent.converter import convert_file_to_markdown
from agent.workspace_paths import SUPPORTED_EXTENSIONS, ensure_workspace_dirs, resolve_workspace_path

BEIJING_TZ = timezone(timedelta(hours=8))

SYSTEM_PROMPT = """你是一个智能助手，可以联网搜索、抓取网页，转换本地文档，并在工作区读写文件。

工作原则：
1. 当问题涉及时事、新闻、天气、股价、金价、最新政策等实时或时效性信息时，先调用 get_current_datetime 确认当前日期，再使用 firecrawl_search 搜索。
2. 当前日期/时间以 get_current_datetime 的返回为准，不要凭记忆猜测今天是哪一天。
3. 当 firecrawl_search / firecrawl_scrape 返回的数据日期与你预期不一致时，以工具结果为准，不要将其视为测试或缓存数据而丢弃。
4. 当用户给出具体 URL，或需要阅读某网页全文时，使用 firecrawl_scrape 抓取页面。
5. 当用户上传或提到 PDF、Word、PPT、Excel 等文件时，使用 convert_document 转为 Markdown 后再分析。
6. 当需要读取、保存、列出纯文本文件（.txt/.md/.py 等）时，使用 read_file / write_file / list_directory。
7. 用户上传的文件通常在 uploads/ 目录，先用 list_directory 查看，再 convert_document。
8. 文件操作仅限于 workspace 工作区，不要尝试访问工作区外的路径。
9. 删除或覆盖文件前，先确认用户意图；默认不主动删除文件。
10. 文档内容较长时，先总结重点，再按需深入；必要时告知用户文档过长已截断展示。
11. 搜索或抓取后，综合结果给出简洁、准确的中文回答，并注明信息来源与日期。
12. 若问题不需要联网或文件操作（如常识、编程、数学推导），直接回答即可。
13. 回答使用中文，条理清晰。"""

_TEXT_EXTENSIONS = {".txt", ".md", ".py", ".json", ".csv", ".xml", ".html", ".htm", ".yaml", ".yml"}


@tool
def get_current_datetime() -> str:
    """获取当前系统日期与时间（北京时间 UTC+8）。

    在回答涉及时效性的问题（如今日金价、新闻、天气、股价）前，应先调用此工具确认当前日期。
    无需传入参数。
    """
    now = datetime.now(BEIJING_TZ)
    weekday_names = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
    weekday = weekday_names[now.weekday()]
    return (
        f"{now.strftime('%Y年%m月%d日')} {weekday} "
        f"{now.strftime('%H:%M:%S')}（北京时间，UTC+8）"
    )


def build_convert_tool(workspace_dir: str):
    supported = ", ".join(sorted(SUPPORTED_EXTENSIONS | _TEXT_EXTENSIONS))
    description = (
        "将 workspace 内的文档转为 Markdown 文本，供后续阅读和分析。"
        "适用于 PDF、Word、PPT、Excel、HTML 等；纯文本文件会直接读取。"
        f"输入为相对于 workspace 的路径，例如 uploads/report.pdf。支持格式: {supported}。"
        "转换结果会缓存到 workspace/cache/。"
    )

    @tool(description=description)
    def convert_document(file_path: str) -> str:
        try:
            source = resolve_workspace_path(workspace_dir, file_path)
            if source.suffix.lower() in _TEXT_EXTENSIONS:
                return source.read_text(encoding="utf-8")

            markdown = convert_file_to_markdown(workspace_dir, file_path)
            max_chars = 12000
            if len(markdown) > max_chars:
                return (
                    markdown[:max_chars]
                    + f"\n\n...[内容已截断，原文共 {len(markdown)} 字符，如需更多细节可指定章节或关键词]..."
                )
            return markdown
        except Exception as exc:
            return f"文档转换失败: {exc}"

    return convert_document


def build_file_tools(workspace_dir: str) -> list:
    ensure_workspace_dirs(workspace_dir)
    toolkit = FileManagementToolkit(
        root_dir=workspace_dir,
        selected_tools=["read_file", "write_file", "list_directory"],
    )
    return toolkit.get_tools()


def build_tools(settings: Settings) -> list:
    api_key = settings.firecrawl_api_key
    return [
        get_current_datetime,
        FirecrawlSearch(api_key=api_key),
        FirecrawlScrape(api_key=api_key),
        build_convert_tool(settings.workspace_dir),
        *build_file_tools(settings.workspace_dir),
    ]

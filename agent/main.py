import sys
import uuid

from langchain_core.messages import HumanMessage, ToolMessage
from langgraph.checkpoint.postgres import PostgresSaver
from openai import APIError

from agent import build_agent, get_settings


def configure_stdout() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


def print_tool_activity(update: dict) -> None:
    if "tools" not in update:
        return
    for message in update["tools"].get("messages", []):
        if isinstance(message, ToolMessage):
            preview = message.content[:120].replace("\n", " ")
            if len(message.content) > 120:
                preview += "..."
            print(f"  [工具完成] {preview}")


def main() -> None:
    configure_stdout()
    settings = get_settings()
    thread_id = settings.thread_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    with PostgresSaver.from_conn_string(settings.database_url) as checkpointer:
        checkpointer.setup()
        agent = build_agent(settings, checkpointer)

        print("LangGraph Agent 已启动（ReAct · Firecrawl · 文件 · MarkItDown）")
        print("图结构: START → agent ⇄ tools → END")
        print(f"模型: {settings.model_name}")
        print(f"工作区: {settings.workspace_dir}")
        print(f"上传目录: {settings.workspace_dir}/uploads")
        print(f"会话 thread_id: {thread_id}")
        print("输入 quit / exit / q 退出\n")

        while True:
            try:
                user_input = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n再见。")
                break

            if not user_input:
                continue
            if user_input.lower() in {"quit", "exit", "q"}:
                print("再见。")
                break

            print("Agent: ", end="", flush=True)

            try:
                for mode, data in agent.stream(
                    {"messages": [HumanMessage(content=user_input)]},
                    config=config,
                    stream_mode=["messages", "updates"],
                ):
                    if mode == "updates":
                        if "tools" in data:
                            print("\n  [正在调用工具...]", flush=True)
                            print_tool_activity(data)
                        continue

                    if mode == "messages":
                        message, metadata = data
                        if metadata.get("langgraph_node") != "agent":
                            continue
                        token = message.content
                        if token and isinstance(token, str):
                            print(token, end="", flush=True)
            except APIError as exc:
                print(f"\n[模型调用失败] {exc}")
                print("请检查 .env 中的 MODEL_NAME 与 OPENAI_BASE_URL 是否正确。\n")
                continue

            print()


if __name__ == "__main__":
    main()

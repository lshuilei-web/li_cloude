from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from agent.config import Settings, create_model
from agent.tools import SYSTEM_PROMPT, build_tools


def build_agent(
    settings: Settings,
    checkpointer: BaseCheckpointSaver,
) -> CompiledStateGraph:
    model: BaseChatModel = create_model(settings)
    tools: list[BaseTool] = build_tools(settings)
    model_with_tools = model.bind_tools(tools)

    def call_model(state: MessagesState) -> dict:
        """agent 节点：流式调用 LLM，汇总 chunk 后写入状态。"""
        messages = [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
        response = None
        for chunk in model_with_tools.stream(messages):
            response = chunk if response is None else response + chunk
        return {"messages": [response]}

    # --- 建图 ---
    builder = StateGraph(MessagesState)

    # 节点
    builder.add_node("agent", call_model)
    builder.add_node("tools", ToolNode(tools))

    # 边
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")

    return builder.compile(checkpointer=checkpointer)

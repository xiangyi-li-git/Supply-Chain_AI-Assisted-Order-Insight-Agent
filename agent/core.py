"""
LangGraph-based BO Fulfillment Tracking Agent.

Uses langgraph.prebuilt.create_react_agent — a production-ready ReAct loop
that handles tool calling, retries, and message history automatically.
"""

import json
import os
from typing import Generator, Optional

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage

from agent.prompts import SYSTEM_PROMPT
from tools.order_tools import FULFILLMENT_TOOLS

load_dotenv()


def _build_llm():
    """Instantiate the LLM based on environment settings."""
    provider = os.getenv("LLM_PROVIDER", "openai").lower()
    temperature = float(os.getenv("LLM_TEMPERATURE", "0"))

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic
        model = os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022")
        return ChatAnthropic(model=model, temperature=temperature)

    # Default: OpenAI
    from langchain_openai import ChatOpenAI
    model = os.getenv("OPENAI_MODEL", "gpt-4o")
    return ChatOpenAI(model=model, temperature=temperature)


def build_agent():
    """Return a compiled LangGraph ReAct agent."""
    from langgraph.prebuilt import create_react_agent

    llm = _build_llm()
    agent = create_react_agent(
        llm,
        tools=FULFILLMENT_TOOLS,
        prompt=SYSTEM_PROMPT,
    )
    return agent


# ---------------------------------------------------------------------------
# Typed event model for the Streamlit UI
# ---------------------------------------------------------------------------

class ToolCallEvent:
    """Agent is about to call a tool."""
    def __init__(self, tool_name: str, tool_args: dict, call_id: str):
        self.tool_name = tool_name
        self.tool_args = tool_args
        self.call_id = call_id


class ToolResultEvent:
    """A tool returned its result."""
    def __init__(self, tool_name: str, content: str, call_id: str):
        self.tool_name = tool_name
        self.content = content
        self.call_id = call_id


class FinalAnswerEvent:
    """The agent produced its final analysis."""
    def __init__(self, content: str):
        self.content = content


# ---------------------------------------------------------------------------
# Streaming runner
# ---------------------------------------------------------------------------

def _extract_api_error(tool_result_content: str) -> Optional[str]:
    """
    Return the error message if the tool result JSON contains an 'error' key,
    otherwise return None (result is valid data).
    """
    try:
        data = json.loads(tool_result_content)
        if isinstance(data, dict) and "error" in data:
            return data["error"]
    except (json.JSONDecodeError, TypeError):
        pass
    return None


def stream_analysis(bo_id: str) -> Generator:
    """
    Stream agent events for a given BO ID.

    Yields:  ToolCallEvent | ToolResultEvent | FinalAnswerEvent

    Partial-data policy:
    - All tools are always allowed to finish — no early abort on a single failure.
    - If AT LEAST ONE tool succeeded, the agent writes a report using whatever
      data is available; failed tools are noted as "数据不可用" in the report.
    - Only if ALL tools failed is the loop stopped and a plain error message
      emitted instead of a report.
    """
    agent = build_agent()
    user_message = (
        f"请对 BO {bo_id} 进行完整的履约追踪分析，"
        "输出 WO 拆分情况、SO 交付明细、风险评估和整体交付率。"
        "请用中文输出报告。"
    )

    # Track processed tool call IDs to avoid double-emitting when tools run
    # in parallel: stream_mode="values" emits one snapshot per agent step,
    # so a single event may contain ALL ToolMessages from a parallel batch.
    seen_call_ids: set = set()
    failed_tools: list = []    # [(tool_name, error_msg), ...]
    succeeded_tools: list = [] # [tool_name, ...]

    for event in agent.stream(
        {"messages": [HumanMessage(content=user_message)]},
        stream_mode="values",
    ):
        last_msg = event["messages"][-1]

        # AI message that contains tool_calls
        if isinstance(last_msg, AIMessage):
            if last_msg.tool_calls:
                for tc in last_msg.tool_calls:
                    yield ToolCallEvent(
                        tool_name=tc["name"],
                        tool_args=tc["args"],
                        call_id=tc["id"],
                    )
            elif last_msg.content:
                # Final text answer (no more tool calls)
                yield FinalAnswerEvent(content=last_msg.content)

        # Tool result(s) — iterate ALL messages to catch parallel batches.
        # When tools run in parallel, one snapshot contains multiple new
        # ToolMessages; checking only last_msg would miss results from earlier
        # tools in the same step.
        elif isinstance(last_msg, ToolMessage):
            for msg in event["messages"]:
                if not isinstance(msg, ToolMessage):
                    continue
                if msg.tool_call_id in seen_call_ids:
                    continue
                seen_call_ids.add(msg.tool_call_id)

                yield ToolResultEvent(
                    tool_name=msg.name,
                    content=msg.content,
                    call_id=msg.tool_call_id,
                )

                api_error = _extract_api_error(msg.content)
                if api_error:
                    failed_tools.append((msg.name, api_error))
                else:
                    succeeded_tools.append(msg.name)

            # After processing this batch: only abort when ALL tools have
            # finished AND every single one failed. If even one succeeded,
            # let the agent continue to write a partial report.
            total_seen = len(failed_tools) + len(succeeded_tools)
            all_tools_done = total_seen >= len(FULFILLMENT_TOOLS)
            if all_tools_done and not succeeded_tools:
                error_lines = "\n".join(
                    f"- `{name}`: {err}" for name, err in failed_tools
                )
                yield FinalAnswerEvent(
                    content=(
                        f"⚠️ 所有工具均返回错误，无法生成报告。\n\n"
                        f"**失败工具：**\n{error_lines}\n\n"
                        f"请检查以下配置后重试：\n"
                        f"- `BO_API_BASE_URL` — Java 服务是否已启动？\n"
                        f"- `BO_API_JWT_TOKEN` — token 是否已过期？\n"
                        f"- `BO_API_COOKIE` — user_token cookie 是否已过期？\n"
                        f"- `USE_MOCK_DATA=true` — 如需使用本地 mock 数据，请设置此项。"
                    )
                )
                return


def run_analysis(bo_id: str) -> dict:
    """
    Blocking runner — collects all events and returns a structured result.
    Suitable for the CLI and tests.
    """
    tool_calls = []
    tool_results = []
    final_answer = ""

    for event in stream_analysis(bo_id):
        if isinstance(event, ToolCallEvent):
            tool_calls.append({"tool": event.tool_name, "args": event.tool_args})
        elif isinstance(event, ToolResultEvent):
            tool_results.append({"tool": event.tool_name, "result": event.content})
        elif isinstance(event, FinalAnswerEvent):
            final_answer = event.content

    return {
        "bo_id": bo_id,
        "tool_calls": tool_calls,
        "tool_results": tool_results,
        "analysis": final_answer,
    }

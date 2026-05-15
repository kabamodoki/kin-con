from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import StructuredTool
from langchain_ollama import ChatOllama
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.prebuilt import create_react_agent
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from pydantic import Field, create_model

from core import config
from core.db import get_db

_BASE_SYSTEM_PROMPT = """あなたは日本語で応答するAIアシスタントです。利用可能なツールを積極的に活用して、ユーザーの質問に答えてください。

ツールの使用判断基準:
- 日時・時刻に関する質問 → get_datetime を使う
- 計算・数式の評価 → calculate を使う
- 情報の保存・記録 → memory_save を使う
- 過去の情報の参照・検索 → memory_recall または memory_list を使う
- おみくじ・運勢 → get_omikuji を使う

ツール名やキーワードが直接登場しなくても、意図を読み取って適切なツールを選択してください。
必ず日本語で回答してください。"""

_CHECKPOINT_DB: str = ""


def _checkpoint_db_path() -> str:
    global _CHECKPOINT_DB
    if not _CHECKPOINT_DB:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        _CHECKPOINT_DB = str(config.DATA_DIR / "checkpoints.db")
    return _CHECKPOINT_DB


def _get_llm() -> ChatOllama:
    try:
        with get_db() as conn:
            row = conn.execute(
                "SELECT host_url, model_name FROM llm_config ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if row:
                return ChatOllama(model=row["model_name"], base_url=row["host_url"])
    except Exception:
        pass
    return ChatOllama(model=config.OLLAMA_MODEL, base_url=config.OLLAMA_BASE_URL)


def _get_system_prompt(message: str) -> str:
    prompt = _BASE_SYSTEM_PROMPT

    try:
        with get_db() as conn:
            rules = conn.execute(
                "SELECT content FROM agent_rules WHERE enabled=1 ORDER BY priority ASC"
            ).fetchall()
            if rules:
                rule_text = "\n".join(f"- {r['content']}" for r in rules)
                prompt += f"\n\n## 絶対ルール（必ず従うこと）\n{rule_text}"
    except Exception:
        pass

    try:
        with get_db() as conn:
            words = [w for w in message.split() if len(w) >= 2]
            if words:
                conditions = " OR ".join("term LIKE ?" for _ in words)
                params = [f"%{w}%" for w in words]
                entries = conn.execute(
                    f"SELECT term, description FROM knowledge_entries WHERE {conditions} LIMIT 5",
                    params,
                ).fetchall()
                if entries:
                    rag_text = "\n".join(f"- {e['term']}: {e['description']}" for e in entries)
                    prompt += f"\n\n## 参考情報（辞書より）\n{rag_text}"
    except Exception:
        pass

    return prompt


def _get_enabled_server_urls() -> list[tuple[str, str]]:
    try:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT name, url FROM mcp_servers WHERE enabled = 1"
            ).fetchall()
            if rows:
                return [(r["name"], r["url"]) for r in rows]
    except Exception:
        pass
    return [("default", config.MCP_SERVER_URL)]


async def _load_tools_from_session(session: ClientSession, server_name: str) -> list[StructuredTool]:
    result = await session.list_tools()
    tools: list[StructuredTool] = []

    for mcp_tool in result.tools:
        tool_name = mcp_tool.name
        tool_desc = mcp_tool.description or ""
        input_schema = mcp_tool.inputSchema or {"type": "object", "properties": {}}

        async def _call(session=session, name=tool_name, **kwargs: Any) -> str:
            call_result = await session.call_tool(name, kwargs)
            if call_result.content:
                return call_result.content[0].text
            return ""

        tool = StructuredTool.from_function(
            coroutine=_call,
            name=tool_name,
            description=tool_desc,
            args_schema=_build_pydantic_model(tool_name, input_schema),
        )
        tools.append(tool)

    return tools


def _build_pydantic_model(name: str, schema: dict) -> type:
    properties = schema.get("properties", {})
    required = set(schema.get("required", []))
    fields: dict[str, Any] = {}
    for prop_name, prop_schema in properties.items():
        description = prop_schema.get("description", "")
        default = ... if prop_name in required else None
        fields[prop_name] = (str, Field(default=default, description=description))
    return create_model(f"{name.capitalize()}Input", **fields)


async def run_agent(
    message: str, session_id: str
) -> AsyncGenerator[dict[str, Any], None]:
    servers = _get_enabled_server_urls()
    system_prompt = _get_system_prompt(message)
    llm = _get_llm()
    db_path = _checkpoint_db_path()

    try:
        async with AsyncExitStack() as stack:
            all_tools: list[StructuredTool] = []

            for server_name, url in servers:
                try:
                    read, write, _ = await stack.enter_async_context(
                        streamablehttp_client(url)
                    )
                    mcp_session = await stack.enter_async_context(
                        ClientSession(read, write)
                    )
                    await mcp_session.initialize()
                    tools = await _load_tools_from_session(mcp_session, server_name)
                    all_tools.extend(tools)
                except Exception as e:
                    yield {"type": "warning", "content": f"MCP server '{server_name}' connection failed: {e}"}

            if not all_tools:
                yield {"type": "error", "content": "利用可能なMCPツールがありません。MCPサーバー設定を確認してください。"}
                yield {"type": "done"}
                return

            checkpointer = await stack.enter_async_context(
                AsyncSqliteSaver.from_conn_string(db_path)
            )

            agent = create_react_agent(
                llm,
                all_tools,
                checkpointer=checkpointer,
                prompt=SystemMessage(content=system_prompt),
            )
            agent_config = {"configurable": {"thread_id": session_id}}

            async for event in agent.astream_events(
                {"messages": [HumanMessage(content=message)]},
                config=agent_config,
                version="v2",
            ):
                yield _parse_event(event)

    except Exception as e:
        yield {"type": "error", "content": str(e)}

    yield {"type": "done"}


def _parse_event(event: dict[str, Any]) -> dict[str, Any]:
    kind = event.get("event", "")
    data = event.get("data", {})

    if kind == "on_chat_model_stream":
        chunk = data.get("chunk")
        if chunk and hasattr(chunk, "content") and chunk.content:
            return {"type": "text_delta", "content": chunk.content}

    elif kind == "on_tool_start":
        return {
            "type": "tool_use",
            "name": event.get("name", ""),
            "input": data.get("input", {}),
        }

    elif kind == "on_tool_end":
        output = data.get("output", "")
        if hasattr(output, "content"):
            output = output.content
        return {
            "type": "tool_result",
            "name": event.get("name", ""),
            "output": str(output),
        }

    return {"type": "skip"}

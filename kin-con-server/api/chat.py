import json
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from pydantic import BaseModel

from agent.graph import run_agent
from core import config
from core.db import get_db

router = APIRouter()


def _check_rate_limit() -> None:
    """直近1分のリクエスト数がレート制限を超えていれば 429 を返す。"""
    with get_db() as conn:
        row = conn.execute(
            "SELECT requests_per_minute FROM rate_limit_config ORDER BY id DESC LIMIT 1"
        ).fetchone()
        limit = row["requests_per_minute"] if row else 10

        one_min_ago = (datetime.now() - timedelta(minutes=1)).isoformat(timespec="seconds")
        recent = conn.execute(
            "SELECT COUNT(*) FROM request_logs WHERE created_at >= ?", (one_min_ago,)
        ).fetchone()[0]

    if recent >= limit:
        raise HTTPException(
            status_code=429,
            detail=f"レート制限超過: {limit}req/min。しばらく待ってから再試行してください。",
        )


class ChatRequest(BaseModel):
    message: str
    session_id: str = ""


@router.post("/chat")
async def chat(req: ChatRequest):
    _check_rate_limit()

    session_id = req.session_id or str(uuid.uuid4())
    tools_used: list[str] = []

    async def event_stream():
        nonlocal tools_used
        async for ev in run_agent(req.message, session_id):
            if ev.get("type") == "skip":
                continue
            if ev.get("type") == "tool_use":
                tools_used.append(ev.get("name", ""))
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

        try:
            with get_db() as conn:
                conn.execute(
                    "INSERT INTO request_logs (session_id, message, tools_used, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    (
                        session_id,
                        req.message,
                        json.dumps(tools_used, ensure_ascii=False),
                        datetime.now().isoformat(timespec="seconds"),
                    ),
                )
                conn.commit()
        except Exception:
            pass

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/agent/invoke")
async def agent_invoke(req: ChatRequest):
    _check_rate_limit()

    session_id = req.session_id or str(uuid.uuid4())
    response_parts: list[str] = []
    tools_used: list[str] = []

    async for ev in run_agent(req.message, session_id):
        if ev.get("type") == "text_delta":
            response_parts.append(ev["content"])
        elif ev.get("type") == "tool_use":
            tools_used.append(ev.get("name", ""))
        elif ev.get("type") == "error":
            raise HTTPException(status_code=500, detail=ev["content"])

    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO request_logs (session_id, message, tools_used, created_at) VALUES (?, ?, ?, ?)",
                (session_id, req.message, json.dumps(tools_used, ensure_ascii=False),
                 __import__("datetime").datetime.now().isoformat(timespec="seconds")),
            )
            conn.commit()
    except Exception:
        pass

    return {
        "response": "".join(response_parts),
        "tools_used": tools_used,
        "session_id": session_id,
    }


@router.get("/tools")
async def list_tools():
    """有効なMCPサーバーすべてからツール一覧を返す。"""
    all_tools: list[dict] = []
    errors: list[str] = []

    with get_db() as conn:
        servers = conn.execute(
            "SELECT name, url FROM mcp_servers WHERE enabled = 1"
        ).fetchall()

    if not servers:
        # DBにサーバーが登録されていない場合は設定ファイルのデフォルトを使用
        servers_to_query = [{"name": "default", "url": config.MCP_SERVER_URL}]
    else:
        servers_to_query = [{"name": r["name"], "url": r["url"]} for r in servers]

    for srv in servers_to_query:
        try:
            async with streamablehttp_client(srv["url"]) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.list_tools()
                    for t in result.tools:
                        all_tools.append({
                            "server": srv["name"],
                            "name": t.name,
                            "description": t.description,
                        })
        except Exception as e:
            errors.append(f"{srv['name']}: {e}")

    return {"tools": all_tools, "errors": errors}


@router.get("/logs")
def get_logs():
    """直近100件のリクエストログを返す。"""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT session_id, message, tools_used, created_at "
            "FROM request_logs ORDER BY created_at DESC LIMIT 100"
        ).fetchall()
    return {
        "logs": [
            {
                "session_id": r["session_id"],
                "message": r["message"],
                "tools_used": json.loads(r["tools_used"] or "[]"),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    }

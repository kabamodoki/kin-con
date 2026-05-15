import json
from datetime import datetime

from fastapi import APIRouter, HTTPException
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from pydantic import BaseModel

from core.db import get_db

router = APIRouter()


class McpServerCreate(BaseModel):
    name: str
    url: str
    enabled: bool = True


class McpServerUpdate(BaseModel):
    name: str | None = None
    url: str | None = None
    enabled: bool | None = None


@router.get("/mcp-servers")
def list_mcp_servers():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, name, url, enabled, tools, created_at, synced_at FROM mcp_servers ORDER BY id"
        ).fetchall()
    return {
        "servers": [
            {
                "id": r["id"],
                "name": r["name"],
                "url": r["url"],
                "enabled": bool(r["enabled"]),
                "tools": json.loads(r["tools"] or "[]"),
                "created_at": r["created_at"],
                "synced_at": r["synced_at"],
            }
            for r in rows
        ]
    }


@router.post("/mcp-servers", status_code=201)
def create_mcp_server(body: McpServerCreate):
    now = datetime.now().isoformat(timespec="seconds")
    with get_db() as conn:
        try:
            conn.execute(
                "INSERT INTO mcp_servers (name, url, enabled, tools, created_at) VALUES (?, ?, ?, ?, ?)",
                (body.name, body.url, int(body.enabled), "[]", now),
            )
            conn.commit()
            row = conn.execute(
                "SELECT id FROM mcp_servers WHERE name = ?", (body.name,)
            ).fetchone()
            return {"id": row["id"], "name": body.name, "url": body.url, "enabled": body.enabled}
        except Exception as e:
            raise HTTPException(status_code=409, detail=str(e))


@router.patch("/mcp-servers/{server_id}")
def update_mcp_server(server_id: int, body: McpServerUpdate):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM mcp_servers WHERE id = ?", (server_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="not found")
        updates = {}
        if body.name is not None:
            updates["name"] = body.name
        if body.url is not None:
            updates["url"] = body.url
        if body.enabled is not None:
            updates["enabled"] = int(body.enabled)
        if not updates:
            return {"ok": True}
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [server_id]
        conn.execute(f"UPDATE mcp_servers SET {set_clause} WHERE id = ?", values)
        conn.commit()
    return {"ok": True}


@router.delete("/mcp-servers/{server_id}", status_code=204)
def delete_mcp_server(server_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM mcp_servers WHERE id = ?", (server_id,))
        conn.commit()


@router.post("/mcp-servers/{server_id}/sync")
async def sync_mcp_server(server_id: int):
    """MCPサーバーに接続してツール一覧を取得し、DBに保存する。"""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM mcp_servers WHERE id = ?", (server_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="not found")
        url = row["url"]

    try:
        async with streamablehttp_client(url) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.list_tools()
                tools = [
                    {"name": t.name, "description": t.description or ""}
                    for t in result.tools
                ]
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"MCP接続エラー: {e}")

    now = datetime.now().isoformat(timespec="seconds")
    with get_db() as conn:
        conn.execute(
            "UPDATE mcp_servers SET tools = ?, synced_at = ? WHERE id = ?",
            (json.dumps(tools, ensure_ascii=False), now, server_id),
        )
        conn.commit()

    return {"tools": tools, "synced_at": now}

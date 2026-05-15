from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.db import get_db

router = APIRouter()


class RuleCreate(BaseModel):
    content: str
    priority: int = 0
    enabled: bool = True


class RuleUpdate(BaseModel):
    content: str | None = None
    priority: int | None = None
    enabled: bool | None = None


@router.get("/agent-rules")
def list_rules():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, content, priority, enabled, created_at FROM agent_rules ORDER BY priority ASC"
        ).fetchall()
    return {"rules": [dict(r) for r in rows]}


@router.post("/agent-rules")
def create_rule(body: RuleCreate):
    now = datetime.now().isoformat(timespec="seconds")
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO agent_rules (content, priority, enabled, created_at) VALUES (?, ?, ?, ?)",
            (body.content, body.priority, int(body.enabled), now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM agent_rules WHERE id=?", (cur.lastrowid,)).fetchone()
    return dict(row)


@router.put("/agent-rules/{rule_id}")
def update_rule(rule_id: int, body: RuleUpdate):
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM agent_rules WHERE id=?", (rule_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Rule not found")
        content = body.content if body.content is not None else existing["content"]
        priority = body.priority if body.priority is not None else existing["priority"]
        enabled = int(body.enabled) if body.enabled is not None else existing["enabled"]
        conn.execute(
            "UPDATE agent_rules SET content=?, priority=?, enabled=? WHERE id=?",
            (content, priority, enabled, rule_id),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM agent_rules WHERE id=?", (rule_id,)).fetchone()
    return dict(row)


@router.delete("/agent-rules/{rule_id}")
def delete_rule(rule_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM agent_rules WHERE id=?", (rule_id,))
        conn.commit()
    return {"ok": True}

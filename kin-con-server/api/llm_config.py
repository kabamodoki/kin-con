from datetime import datetime

import httpx
from fastapi import APIRouter
from pydantic import BaseModel

from core import config
from core.db import get_db

router = APIRouter()

PRESET_MODELS = [
    {"name": "qwen2.5:7b", "description": "日本語対応・現行デフォルト"},
    {"name": "qwen2.5:3b", "description": "軽量版・低スペック環境向け"},
    {"name": "sarashina2-7b", "description": "日本語特化（GGUF手動インポート必要）"},
    {"name": "llama3.2", "description": "英語汎用"},
]


class LlmConfigUpdate(BaseModel):
    host_url: str
    model_name: str


@router.get("/llm-config")
def get_llm_config():
    with get_db() as conn:
        row = conn.execute(
            "SELECT host_url, model_name, updated_at FROM llm_config ORDER BY id DESC LIMIT 1"
        ).fetchone()
    current = dict(row) if row else {
        "host_url": config.OLLAMA_BASE_URL,
        "model_name": config.OLLAMA_MODEL,
        "updated_at": None,
    }
    return {"current": current, "presets": PRESET_MODELS}


@router.put("/llm-config")
def update_llm_config(body: LlmConfigUpdate):
    now = datetime.now().isoformat(timespec="seconds")
    with get_db() as conn:
        existing = conn.execute("SELECT id FROM llm_config ORDER BY id DESC LIMIT 1").fetchone()
        if existing:
            conn.execute(
                "UPDATE llm_config SET host_url=?, model_name=?, updated_at=? WHERE id=?",
                (body.host_url, body.model_name, now, existing["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO llm_config (host_url, model_name, updated_at) VALUES (?, ?, ?)",
                (body.host_url, body.model_name, now),
            )
        conn.commit()
    return {"ok": True, "host_url": body.host_url, "model_name": body.model_name}


@router.post("/llm-config/test")
async def test_llm_config(body: LlmConfigUpdate):
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{body.host_url.rstrip('/')}/api/tags")
            resp.raise_for_status()
            models = [m["name"] for m in resp.json().get("models", [])]
            available = body.model_name in models
            return {
                "ok": True,
                "reachable": True,
                "model_available": available,
                "available_models": models,
            }
    except Exception as e:
        return {"ok": False, "reachable": False, "error": str(e)}

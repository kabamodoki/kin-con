from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel

from core.db import get_db

router = APIRouter()


class RateLimitUpdate(BaseModel):
    requests_per_minute: int


@router.get("/rate-limit")
def get_rate_limit():
    with get_db() as conn:
        row = conn.execute(
            "SELECT requests_per_minute, updated_at FROM rate_limit_config ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return {
        "requests_per_minute": row["requests_per_minute"],
        "updated_at": row["updated_at"],
    }


@router.put("/rate-limit")
def update_rate_limit(body: RateLimitUpdate):
    if body.requests_per_minute < 1:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail="requests_per_minute must be >= 1")

    now = datetime.now().isoformat(timespec="seconds")
    with get_db() as conn:
        conn.execute(
            "UPDATE rate_limit_config SET requests_per_minute = ?, updated_at = ?",
            (body.requests_per_minute, now),
        )
        conn.commit()
    return {"requests_per_minute": body.requests_per_minute, "updated_at": now}

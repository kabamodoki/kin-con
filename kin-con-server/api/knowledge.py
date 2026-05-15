import io
import json
from datetime import datetime

from fastapi import APIRouter, HTTPException, UploadFile, File
from langchain_ollama import ChatOllama
from pydantic import BaseModel

from core import config
from core.db import get_db

router = APIRouter()


class EntryCreate(BaseModel):
    term: str
    description: str
    source: str | None = None


class EntryUpdate(BaseModel):
    term: str | None = None
    description: str | None = None


class BulkCreate(BaseModel):
    entries: list[EntryCreate]


@router.get("/knowledge")
def list_entries():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, term, description, source, created_at FROM knowledge_entries ORDER BY id DESC"
        ).fetchall()
    return {"entries": [dict(r) for r in rows]}


@router.post("/knowledge")
def create_entry(body: EntryCreate):
    now = datetime.now().isoformat(timespec="seconds")
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO knowledge_entries (term, description, source, created_at) VALUES (?, ?, ?, ?)",
            (body.term, body.description, body.source, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM knowledge_entries WHERE id=?", (cur.lastrowid,)).fetchone()
    return dict(row)


@router.put("/knowledge/{entry_id}")
def update_entry(entry_id: int, body: EntryUpdate):
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM knowledge_entries WHERE id=?", (entry_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Entry not found")
        term = body.term if body.term is not None else existing["term"]
        description = body.description if body.description is not None else existing["description"]
        conn.execute(
            "UPDATE knowledge_entries SET term=?, description=? WHERE id=?",
            (term, description, entry_id),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM knowledge_entries WHERE id=?", (entry_id,)).fetchone()
    return dict(row)


@router.delete("/knowledge/{entry_id}")
def delete_entry(entry_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM knowledge_entries WHERE id=?", (entry_id,))
        conn.commit()
    return {"ok": True}


@router.post("/knowledge/bulk")
def bulk_create(body: BulkCreate):
    now = datetime.now().isoformat(timespec="seconds")
    created = []
    with get_db() as conn:
        for e in body.entries:
            cur = conn.execute(
                "INSERT INTO knowledge_entries (term, description, source, created_at) VALUES (?, ?, ?, ?)",
                (e.term, e.description, e.source, now),
            )
            created.append(cur.lastrowid)
        conn.commit()
    return {"created": len(created)}


def _extract_text(content: bytes, filename: str) -> str:
    if filename.lower().endswith(".pdf"):
        try:
            from pypdf import PdfReader
        except ImportError:
            raise HTTPException(status_code=500, detail="PDF対応ライブラリが見つかりません")
        reader = PdfReader(io.BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n".join(pages).strip()
        if not text:
            raise HTTPException(status_code=400, detail="PDFからテキストを抽出できませんでした。スキャンPDF（画像PDF）は非対応です。")
        return text
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="UTF-8 テキストファイルまたはPDFのみ対応しています")


def _sample_text(text: str, max_chars: int = 6000) -> str:
    if len(text) <= max_chars:
        return text
    # 先頭・中間・末尾から均等に取得してコンテンツをカバーする
    chunk = max_chars // 3
    mid = len(text) // 2
    parts = [
        text[:chunk],
        text[mid - chunk // 2: mid + chunk // 2],
        text[-chunk:],
    ]
    return "\n...\n".join(parts)


@router.post("/knowledge/upload")
async def upload_document(file: UploadFile = File(...)):
    content = await file.read()
    text = _extract_text(content, file.filename or "")

    if len(text) > 50000:
        text = text[:50000]

    sample = _sample_text(text, max_chars=6000)

    llm = ChatOllama(model=config.OLLAMA_MODEL, base_url=config.OLLAMA_BASE_URL)

    extraction_prompt = (
        '以下のテキストから業務用語・専門用語とその説明を抽出してください。\n'
        'JSON配列形式で返してください。各要素は {"term": "用語名", "description": "説明"} の形式にしてください。\n'
        '最大20件まで抽出してください。説明は1〜2文で簡潔にしてください。\n\n'
        'テキスト:\n'
        + sample +
        '\n\nJSON配列のみを返してください（説明文は不要）:'
    )

    try:
        response = llm.invoke(extraction_prompt)
        raw = response.content if hasattr(response, "content") else str(response)

        start = raw.find("[")
        end = raw.rfind("]") + 1
        if start == -1 or end == 0:
            raise ValueError("JSON配列が見つかりません")

        candidates = json.loads(raw[start:end])
        valid = [
            {"term": str(c.get("term", "")), "description": str(c.get("description", ""))}
            for c in candidates
            if c.get("term") and c.get("description")
        ]
        return {"candidates": valid, "filename": file.filename}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"解析エラー: {e}")

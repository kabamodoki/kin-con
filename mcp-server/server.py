import ast
import operator
import os
import sqlite3
from datetime import datetime
from pathlib import Path

import httpx
from mcp.server.fastmcp import FastMCP

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
DB_PATH = DATA_DIR / "memory.db"
OMIKUJI_URL = os.getenv("OMIKUJI_URL", "http://omikuji-api:8002/fortune")

mcp = FastMCP("kin-con-tools", host="0.0.0.0", port=8001)


def get_db() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS memories (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            key        TEXT NOT NULL,
            content    TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    return conn


def _safe_eval(expression: str) -> float:
    """AST ベースの安全な数式評価器。eval() は使わない。"""
    _ops = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Pow: operator.pow,
        ast.USub: operator.neg,
    }

    def _eval(node):
        if isinstance(node, ast.Constant):
            if not isinstance(node.value, (int, float)):
                raise ValueError("数値以外は計算できません")
            return node.value
        if isinstance(node, ast.BinOp):
            return _ops[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp):
            return _ops[type(node.op)](_eval(node.operand))
        raise ValueError(f"サポートされていない演算: {type(node).__name__}")

    tree = ast.parse(expression.strip(), mode="eval")
    return _eval(tree.body)


@mcp.tool()
def get_datetime() -> str:
    """現在の日時を ISO 形式で返す。"""
    return datetime.now().isoformat(timespec="seconds")


@mcp.tool()
def memory_save(key: str, content: str) -> str:
    """指定したキーでメモリを保存する。同じキーで複数保存可能。"""
    conn = get_db()
    conn.execute(
        "INSERT INTO memories (key, content, created_at) VALUES (?, ?, ?)",
        (key, content, datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()
    conn.close()
    return f"保存しました: [{key}] {content}"


@mcp.tool()
def memory_recall(query: str) -> str:
    """キーまたは内容にクエリが含まれるメモリを検索して返す。"""
    conn = get_db()
    rows = conn.execute(
        "SELECT key, content, created_at FROM memories "
        "WHERE key LIKE ? OR content LIKE ? "
        "ORDER BY created_at DESC LIMIT 10",
        (f"%{query}%", f"%{query}%"),
    ).fetchall()
    conn.close()
    if not rows:
        return f"「{query}」に関するメモリは見つかりませんでした。"
    lines = [f"[{r[0]}] {r[1]}  ({r[2]})" for r in rows]
    return "\n".join(lines)


@mcp.tool()
def memory_list() -> str:
    """保存済みのメモリをすべて一覧表示する（最新50件）。"""
    conn = get_db()
    rows = conn.execute(
        "SELECT key, content, created_at FROM memories ORDER BY created_at DESC LIMIT 50"
    ).fetchall()
    conn.close()
    if not rows:
        return "保存済みのメモリはありません。"
    lines = [f"[{r[0]}] {r[1]}  ({r[2]})" for r in rows]
    return "\n".join(lines)


@mcp.tool()
def calculate(expression: str) -> str:
    """四則演算・べき乗を含む数式を安全に計算する。例: '2 ** 10 + 3 * 4'"""
    try:
        result = _safe_eval(expression)
        return f"{expression} = {result}"
    except (KeyError, ValueError, ZeroDivisionError, SyntaxError) as e:
        return f"計算エラー: {e}"


@mcp.tool()
def get_omikuji() -> str:
    """おみくじを引く。ランダムな運勢・メッセージ・ラッキーカラー・ラッキーナンバーを返す。"""
    try:
        resp = httpx.get(OMIKUJI_URL, timeout=5)
        resp.raise_for_status()
        data = resp.json()
        return (
            f"運勢: {data['fortune']}\n"
            f"メッセージ: {data['message']}\n"
            f"ラッキーカラー: {data['lucky_color']}\n"
            f"ラッキーナンバー: {data['lucky_number']}"
        )
    except Exception as e:
        return f"おみくじサービスに接続できませんでした: {e}"


if __name__ == "__main__":
    mcp.run(transport="streamable-http")

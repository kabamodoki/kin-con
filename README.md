# kin-con

**自律AIエージェント実行基盤のOSS。**  
LLM（Ollama）× MCP（Model Context Protocol）× LangGraph によるセルフホスト型エージェント環境。

> SoftBank Agentic Star のようなエージェント基盤を、自分のマシンで動かすことをコンセプトにしています。

---

## スクリーンショット

### チャット画面
![チャット画面](README_images/chat.png)

### メトリクス
![メトリクス画面](README_images/metric.png)

### 辞書・ナレッジ（RAG）
![辞書・ナレッジ画面](README_images/naregi.png)

### 設定画面
![設定画面](README_images/settings.png)

### MCPサーバー管理
![MCPサーバー画面](README_images/mcp.png)

### ログ
![ログ画面](README_images/log.png)

---

## 特徴

- **MCPゲートウェイ** — 複数のMCPサーバーを登録・管理し、エージェントがツールを横断利用
- **セッション記憶** — LangGraph checkpointer（SQLite）で会話履歴を永続化
- **RAG辞書** — 業務用語をDBに登録し、リクエスト時にシステムプロンプトへ自動注入
- **ドキュメント解析** — `.txt` / `.md` / `.pdf` をアップロードするとLLMが用語を自動抽出
- **絶対ルール** — エージェントに必ず従わせるルールをUIから設定
- **LLM設定** — OllamaのホストURL・モデルをUIから切り替え（疎通確認付き）
- **メトリクス** — リクエスト数・ツール使用ランキング・時系列グラフ（Chart.js）
- **Agent Invoke API** — チャットUIと同じエージェントをREST APIとして外部公開

---

## クイックスタート

### 1. 起動

```bash
git clone https://github.com/yourname/kin-con.git
cd kin-con
docker compose up -d
```

### 2. モデルをダウンロード（初回のみ）

```bash
docker compose exec ollama ollama pull qwen2.5:7b
```

### 3. ブラウザで開く

```
http://localhost:8080
```

---

## アーキテクチャ

```
ブラウザ (SPA)
  │  HTTP / SSE
  ▼
kin-con-server :8000     FastAPI + LangGraph ReAct
  │  MCP (Streamable HTTP)
  ├──▶ mcp-server :8001  FastMCP（標準ツール群）
  │
  └──▶ ollama :11434     ローカルLLM（qwen2.5:7b など）
```

---

## MCPツール（標準搭載）

| ツール | 説明 |
|--------|------|
| `get_datetime` | 現在の日時を返す |
| `memory_save` | キーと内容でメモリを保存 |
| `memory_recall` | キーワードでメモリを検索 |
| `memory_list` | 保存済みメモリ一覧 |
| `calculate` | 数式を安全に計算 |
| `get_omikuji` | おみくじを引く |

MCPサーバーは設定画面から追加可能。複数サーバーのツールをマージして使用できます。

---

## API

| エンドポイント | 説明 |
|---------------|------|
| `POST /api/chat` | チャット（SSEストリーミング） |
| `POST /api/agent/invoke` | エージェント呼び出し（非ストリーミングREST） |
| `GET /api/tools` | 利用可能ツール一覧 |
| `GET /api/metrics?range=1h` | メトリクス取得（range: 5m/10m/30m/1h/6h/24h/1w） |
| `GET /api/logs` | リクエストログ |
| `GET /api/agent-rules` | 絶対ルール一覧 |
| `GET /api/llm-config` | LLM設定取得 |
| `GET /api/knowledge` | 辞書エントリ一覧 |
| `POST /api/knowledge/upload` | ドキュメントアップロード→用語抽出 |
| `GET /health` | ヘルスチェック |

### Agent Invoke API 例

```bash
curl -X POST http://localhost:8080/api/agent/invoke \
  -H "Content-Type: application/json" \
  -d '{"message": "今日の日時を教えて", "session_id": "my-session"}'
```

```json
{
  "response": "現在の日時は 2026年05月15日 01時00分00秒 です。",
  "tools_used": ["get_datetime"],
  "session_id": "my-session"
}
```

---

## 環境変数

| 変数 | デフォルト | 説明 |
|------|----------|------|
| `OLLAMA_MODEL` | `qwen2.5:7b` | 使用するOllamaモデル名 |
| `OLLAMA_BASE_URL` | `http://ollama:11434` | OllamaサーバーURL |
| `MCP_SERVER_URL` | `http://mcp-server:8001/mcp` | デフォルトMCPサーバーURL |

LLMの設定はUIの「設定」画面からも変更可能（DB優先）。

---

## 技術スタック

| レイヤー | 技術 |
|---------|------|
| エージェント | LangGraph（ReAct） + LangChain |
| LLM | Ollama（qwen2.5:7b デフォルト） |
| MCP | mcp Python SDK（Streamable HTTP） |
| バックエンド | FastAPI + uvicorn |
| DB | SQLite（会話履歴・ログ・設定） |
| フロントエンド | Vanilla JS SPA + Chart.js |
| インフラ | Docker Compose |

---

## ライセンス

MIT

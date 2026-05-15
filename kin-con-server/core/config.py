import os
from pathlib import Path

MCP_SERVER_URL: str = os.getenv("MCP_SERVER_URL", "http://localhost:8001/mcp")
OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "llama3.2")
DATA_DIR: Path = Path(os.getenv("DATA_DIR", "/data"))
LOG_DB_PATH: Path = DATA_DIR / "logs.db"

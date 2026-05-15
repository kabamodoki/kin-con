from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api.agent_rules import router as agent_rules_router
from api.chat import router as chat_router
from api.knowledge import router as knowledge_router
from api.llm_config import router as llm_config_router
from api.mcp_servers import router as mcp_servers_router
from api.metrics import router as metrics_router
from api.rate_limit import router as rate_limit_router

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="kin-con", version="0.3.0", lifespan=lifespan)

app.include_router(chat_router, prefix="/api")
app.include_router(metrics_router, prefix="/api")
app.include_router(rate_limit_router, prefix="/api")
app.include_router(mcp_servers_router, prefix="/api")
app.include_router(agent_rules_router, prefix="/api")
app.include_router(llm_config_router, prefix="/api")
app.include_router(knowledge_router, prefix="/api")

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def root():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health():
    return {"status": "ok"}

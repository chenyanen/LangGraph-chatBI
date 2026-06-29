import time
import uuid
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from loguru import logger

from src.graph import create_app, create_sql_only_app
from src.models.schemas import QueryState
from src.api.admin_router import router as admin_router
from src.services.history_service import HistoryService

app = FastAPI(
    title="IQS - Intelligent Query System",
    version="0.1.0",
    description="ChatBI 智能查询系统 API，支持自然语言转 SQL 查询。",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Admin API routes
app.include_router(admin_router)

# Compile the LangGraph workflow once at startup
graph_app = create_app()
sql_only_app = create_sql_only_app()
history_service = HistoryService()


class QueryRequest(BaseModel):
    query: str
    session_id: str | None = None

    model_config = {
        "json_schema_extra": {
            "examples": [
                {"query": "截至今天海南35kV线路覆冰线路条数"},
                {"query": "查询广东电网110kV及以上覆冰比值超阈值的线路明细", "session_id": "test-001"},
            ]
        }
    }


class QueryResponse(BaseModel):
    session_id: str
    query: str
    rewritten_query: str
    summary: str
    show_details: list[dict]
    generated_sql: str
    query_results: list[dict]
    table_headers: list[str]
    error: str


class SqlGenerateRequest(BaseModel):
    query: str
    session_id: str | None = None

    model_config = {
        "json_schema_extra": {
            "examples": [
                {"query": "截至今天海南35kV线路覆冰线路条数"},
                {"query": "查询广东电网110kV及以上覆冰比值超阈值的线路明细"},
            ]
        }
    }


class SubQuerySqlItem(BaseModel):
    sub_query: str = Field(description="子问题")
    generated_sql: str = Field(description="生成的 SQL")
    error: str = Field(default="", description="错误信息（如有）")


class SqlGenerateResponse(BaseModel):
    session_id: str
    query: str
    rewritten_query: str
    generated_sql: str = Field(description="所有子问题生成的 SQL，以分号连接")
    sub_queries: list[SubQuerySqlItem] = Field(default=[], description="各子问题的 SQL 详情")
    error: str


@app.post(
    "/query",
    response_model=QueryResponse,
    summary="全流程查询",
    description="自然语言全流程查询：意图分类 → 改写 → SQL 生成 → 执行 → 摘要。返回查询结果和可视化建议。",
    tags=["查询"],
)
async def query(req: QueryRequest):
    """ChatBI 全流程查询，包含 SQL 执行和结果摘要。"""
    session_id = req.session_id or str(uuid.uuid4())
    logger.info(f"[API] Query: {req.query}, Session: {session_id}")

    initial_state = QueryState(
        query=req.query,
        session_id=session_id,
    )

    start = time.time()
    try:
        result = await graph_app.ainvoke(initial_state)
        state = result if isinstance(result, QueryState) else QueryState(**result)

        response = QueryResponse(
            session_id=session_id,
            query=state.query,
            rewritten_query=state.rewritten_query,
            summary=state.summary,
            show_details=state.show_details,
            generated_sql=state.generated_sql,
            query_results=state.query_results,
            table_headers=state.table_headers,
            error=state.error,
        )
    except Exception as e:
        logger.error(f"[API] Error: {e}")
        response = QueryResponse(
            session_id=session_id,
            query=req.query,
            rewritten_query=req.query,
            summary=f"处理失败: {str(e)}",
            show_details=[],
            generated_sql="",
            query_results=[],
            table_headers=[],
            error=str(e),
        )

    duration = int((time.time() - start) * 1000)
    try:
        history_service.save({
            "session_id": session_id,
            "query": response.query,
            "rewritten_query": response.rewritten_query,
            "generated_sql": response.generated_sql,
            "query_results": response.query_results,
            "table_headers": response.table_headers,
            "show_details": response.show_details,
            "summary": response.summary,
            "error": response.error,
            "duration": duration,
        })
    except Exception as e:
        logger.warning(f"[API] Failed to save history: {e}")

    return response


@app.post(
    "/sql/generate",
    response_model=SqlGenerateResponse,
    summary="SQL 生成",
    description="根据自然语言问题生成 SQL，不执行查询。支持子问题分解，返回每个子问题对应的 SQL。",
    tags=["查询"],
)
async def sql_generate(req: SqlGenerateRequest):
    """仅生成 SQL，不执行查询。适用于外部系统获取 SQL 后自行执行。"""
    session_id = req.session_id or str(uuid.uuid4())
    logger.info(f"[API] SQL Generate: {req.query}, Session: {session_id}")

    initial_state = QueryState(
        query=req.query,
        session_id=session_id,
        pipeline_mode="sql_only",
    )

    try:
        result = await sql_only_app.ainvoke(initial_state)
        state = result if isinstance(result, QueryState) else QueryState(**result)

        sub_queries = [
            SubQuerySqlItem(
                sub_query=r.sub_query,
                generated_sql=r.generated_sql,
                error=r.error,
            )
            for r in state.sub_query_results
        ] if state.sub_query_results else []

        response = SqlGenerateResponse(
            session_id=session_id,
            query=state.query,
            rewritten_query=state.rewritten_query,
            generated_sql=state.generated_sql,
            sub_queries=sub_queries,
            error=state.error,
        )
    except Exception as e:
        logger.error(f"[API] SQL Generate Error: {e}")
        response = SqlGenerateResponse(
            session_id=session_id,
            query=req.query,
            rewritten_query=req.query,
            generated_sql="",
            sub_queries=[],
            error=str(e),
        )

    return response


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/config/example-queries")
async def get_example_queries():
    from config.settings import get_settings
    import json
    settings = get_settings()
    try:
        return {"queries": json.loads(settings.example_queries)}
    except json.JSONDecodeError:
        return {"queries": []}


# ─── Serve Vue frontend (production) ──────────────────────────────────────

DIST_DIR = Path(__file__).parent.parent.parent / "frontend" / "dist"

if DIST_DIR.exists():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="static-assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        file_path = DIST_DIR / full_path
        if file_path.is_file():
            return FileResponse(file_path)
        return FileResponse(DIST_DIR / "index.html")

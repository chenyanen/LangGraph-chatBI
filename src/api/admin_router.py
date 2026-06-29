from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile, File
from loguru import logger
from pydantic import BaseModel

from config.settings import get_settings
from src.services.history_service import HistoryService

router = APIRouter(prefix="/api/admin", tags=["admin"])

_history: HistoryService | None = None

PROJECT_ROOT = Path(__file__).parent.parent.parent
PROMPTS_DIR = PROJECT_ROOT / "prompts"
DDL_DIR = PROJECT_ROOT / "data" / "ddl"
DOC_DIR = PROJECT_ROOT / "data" / "doc"
METRICS_DIR = PROJECT_ROOT / "data" / "metrics"


def _get_history() -> HistoryService:
    global _history
    if _history is None:
        _history = HistoryService()
    return _history


def _list_files(directory: Path) -> list[dict]:
    """列出目录下所有文件，返回名称、大小、修改时间。"""
    if not directory.exists():
        return []
    files = []
    for f in sorted(directory.iterdir()):
        if f.is_file():
            stat = f.stat()
            files.append({
                "name": f.name,
                "size": stat.st_size,
                "modified": stat.st_mtime,
            })
    return files


def _read_file_content(filepath: Path) -> str:
    """读取文件内容，txt 直接读取，docx 提取纯文本。"""
    suffix = filepath.suffix.lower()
    if suffix == ".docx":
        try:
            from docx import Document
            doc = Document(str(filepath))
            return "\n".join(p.text for p in doc.paragraphs)
        except ImportError:
            raise HTTPException(500, "python-docx 未安装，无法读取 docx 文件")
    return filepath.read_text(encoding="utf-8")


# ─── Knowledge ────────────────────────────────────────────────────────────

@router.get("/knowledge/ddl")
async def list_ddl():
    return _list_files(DDL_DIR)


@router.get("/knowledge/ddl/{name}")
async def get_ddl_file(name: str):
    path = DDL_DIR / name
    if not path.exists():
        raise HTTPException(404, f"DDL 文件 '{name}' 不存在")
    return {"name": name, "content": _read_file_content(path)}


@router.post("/knowledge/ddl")
async def upload_ddl(file: UploadFile = File(...)):
    DDL_DIR.mkdir(parents=True, exist_ok=True)
    dest = DDL_DIR / file.filename
    content = await file.read()
    dest.write_bytes(content)
    return {"ok": True, "name": file.filename}


class CreateFileBody(BaseModel):
    name: str
    content: str = ""


@router.post("/knowledge/ddl/create")
async def create_ddl(body: CreateFileBody):
    DDL_DIR.mkdir(parents=True, exist_ok=True)
    if not body.name:
        raise HTTPException(400, "文件名不能为空")
    # Add extension if missing
    name = body.name if "." in body.name else body.name + ".txt"
    dest = DDL_DIR / name
    if dest.exists():
        raise HTTPException(409, f"文件 '{name}' 已存在")
    dest.write_text(body.content, encoding="utf-8")
    return {"ok": True, "name": name}


class FileContent(BaseModel):
    content: str


@router.put("/knowledge/ddl/{name}")
async def update_ddl(name: str, body: FileContent):
    path = DDL_DIR / name
    if not path.exists():
        raise HTTPException(404, f"DDL 文件 '{name}' 不存在")
    path.write_text(body.content, encoding="utf-8")
    return {"ok": True}


@router.delete("/knowledge/ddl/{name}")
async def delete_ddl(name: str):
    path = DDL_DIR / name
    if not path.exists():
        raise HTTPException(404, f"DDL 文件 '{name}' 不存在")
    path.unlink()
    return {"ok": True}


@router.post("/knowledge/generate-docs")
async def generate_all_docs():
    """从所有 DDL 文件批量生成业务文档（异步任务）。"""
    from src.services.doc_generator_service import get_doc_generator
    svc = get_doc_generator()
    task_id = await svc.generate_all_docs_async()
    if not task_id:
        raise HTTPException(400, "未找到 DDL 文件")
    return {"ok": True, "task_id": task_id, "message": "任务已启动，请轮询查询状态"}


@router.get("/knowledge/generate-docs/status/{task_id}")
async def get_generate_task_status(task_id: str):
    """查询文档生成任务状态。"""
    from src.services.doc_generator_service import get_task_status
    status = get_task_status()
    task = status.get(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    return task


@router.post("/knowledge/ddl/{name}/generate-doc")
async def generate_single_doc(name: str):
    """从单个 DDL 文件生成业务文档（需要读取所有 DDL 作为上下文）。"""
    from src.services.doc_generator_service import get_doc_generator, backup_if_exists
    # 提取表名（去掉扩展名）
    table_name = Path(name).stem
    svc = get_doc_generator()
    doc_content = await svc.generate_single_doc(table_name)
    if not doc_content:
        raise HTTPException(500, f"生成文档失败，请查看日志")
    # 保存文档（覆盖前备份已有文件）
    DOC_DIR.mkdir(parents=True, exist_ok=True)
    doc_file = DOC_DIR / f"{table_name}.txt"
    backup_if_exists(doc_file)
    doc_file.write_text(doc_content, encoding="utf-8")
    return {"ok": True, "name": f"{table_name}.txt", "content": doc_content}


# ─── SQL Pairs ─────────────────────────────────────────────────────────────

@router.get("/sql-pairs")
async def list_sql_pairs():
    """列出所有 SQL 模板对。"""
    from src.services.sql_pair_service import get_sql_pair_service
    svc = get_sql_pair_service()
    return svc.load_all()


class SqlPairBody(BaseModel):
    question: str
    template_sql: str


@router.post("/sql-pairs")
async def create_sql_pair(body: SqlPairBody):
    """新增 SQL 模板对。"""
    from src.services.sql_pair_service import get_sql_pair_service
    svc = get_sql_pair_service()
    filename = "custom.yaml"
    svc.save_pair(filename, {"question": body.question, "template_sql": body.template_sql})
    return {"ok": True, "filename": filename}


@router.put("/sql-pairs/{filename}/{index}")
async def update_sql_pair(filename: str, index: int, body: SqlPairBody):
    """更新指定 SQL 模板对。"""
    from src.services.sql_pair_service import get_sql_pair_service
    svc = get_sql_pair_service()
    try:
        svc.update_pair(filename, index, {"question": body.question, "template_sql": body.template_sql})
    except IndexError as e:
        raise HTTPException(404, str(e))
    return {"ok": True}


@router.delete("/sql-pairs/{filename}/{index}")
async def delete_sql_pair(filename: str, index: int):
    """删除指定 SQL 模板对。"""
    from src.services.sql_pair_service import get_sql_pair_service
    svc = get_sql_pair_service()
    try:
        svc.delete_pair(filename, index)
    except IndexError as e:
        raise HTTPException(404, str(e))
    return {"ok": True}


class SqlPairBatchDeleteItem(BaseModel):
    filename: str
    index: int


class SqlPairBatchDeleteBody(BaseModel):
    items: list[SqlPairBatchDeleteItem]


@router.post("/sql-pairs/batch-delete")
async def batch_delete_sql_pairs(body: SqlPairBatchDeleteBody):
    """批量删除 SQL 模板对。"""
    from src.services.sql_pair_service import get_sql_pair_service
    svc = get_sql_pair_service()
    items = [{"filename": item.filename, "index": item.index} for item in body.items]
    deleted = svc.batch_delete_pairs(items)
    return {"ok": True, "deleted": deleted}


@router.post("/sql-pairs/import")
async def import_sql_pairs(file: UploadFile = File(...)):
    """导入 YAML 文件。"""
    from src.services.sql_pair_service import get_sql_pair_service
    svc = get_sql_pair_service()
    content = (await file.read()).decode("utf-8")
    try:
        count = svc.import_yaml(content, filename=file.filename or "imported.yaml")
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "count": count}


@router.get("/sql-pairs/export")
async def export_sql_pairs():
    """导出所有 SQL 模板对为 YAML。"""
    from src.services.sql_pair_service import get_sql_pair_service
    svc = get_sql_pair_service()
    content = svc.export_yaml()
    from fastapi.responses import Response
    return Response(content, media_type="text/yaml",
                    headers={"Content-Disposition": "attachment; filename=sql_pairs.yaml"})


@router.get("/knowledge/docs")
async def list_docs():
    return _list_files(DOC_DIR)


@router.post("/sql-pairs/train")
async def train_corpus():
    """启动语料训练任务：从 SQL 模板对中提取表业务描述，写入 Neo4j。"""
    from src.services.corpus_training_service import get_corpus_training_service
    svc = get_corpus_training_service()
    task_id = await svc.train_async()
    return {"ok": True, "task_id": task_id}


@router.get("/sql-pairs/train/status/{task_id}")
async def get_train_status(task_id: str):
    """查询语料训练任务状态。"""
    from src.services.task_progress import get_progress
    progress = get_progress()
    task = progress.get(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    return task


@router.get("/knowledge/docs/{name}")
async def get_doc_file(name: str):
    path = DOC_DIR / name
    if not path.exists():
        raise HTTPException(404, f"文档 '{name}' 不存在")
    return {"name": name, "content": _read_file_content(path)}


@router.post("/knowledge/docs")
async def upload_doc(file: UploadFile = File(...)):
    DOC_DIR.mkdir(parents=True, exist_ok=True)
    dest = DOC_DIR / file.filename
    content = await file.read()
    dest.write_bytes(content)
    return {"ok": True, "name": file.filename}


@router.post("/knowledge/docs/create")
async def create_doc(body: CreateFileBody):
    DOC_DIR.mkdir(parents=True, exist_ok=True)
    if not body.name:
        raise HTTPException(400, "文件名不能为空")
    # Add extension if missing
    name = body.name if "." in body.name else body.name + ".txt"
    dest = DOC_DIR / name
    if dest.exists():
        raise HTTPException(409, f"文件 '{name}' 已存在")
    dest.write_text(body.content, encoding="utf-8")
    return {"ok": True, "name": name}


@router.put("/knowledge/docs/{name}")
async def update_doc(name: str, body: FileContent):
    path = DOC_DIR / name
    if not path.exists():
        raise HTTPException(404, f"文档 '{name}' 不存在")
    path.write_text(body.content, encoding="utf-8")
    return {"ok": True}


@router.delete("/knowledge/docs/{name}")
async def delete_doc(name: str):
    path = DOC_DIR / name
    if not path.exists():
        raise HTTPException(404, f"文档 '{name}' 不存在")
    path.unlink()
    return {"ok": True}


# ─── Graph Sync ───────────────────────────────────────────────────────────

@router.post("/graph/sync")
async def sync_to_neo4j():
    """异步同步到 Neo4j，返回任务 ID 供前端轮询。"""
    from src.services.graph_manage_service import GraphManageService
    svc = GraphManageService()
    task_id = await svc.sync_to_neo4j_async()
    return {"ok": True, "task_id": task_id}


@router.get("/graph/sync/status/{task_id}")
async def get_sync_task_status(task_id: str):
    """查询同步任务状态。"""
    from src.services.task_progress import get_progress
    progress = get_progress()
    task = progress.get(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    return task


# ─── Neo4j Export / Import / Backup / Restore ─────────────────────────────

@router.get("/graph/export")
async def export_neo4j():
    """导出 Neo4j 全部数据为 Excel 文件。"""
    from src.services.neo4j_export_service import export_to_excel
    from fastapi.responses import Response
    try:
        data = export_to_excel()
        filename = f"neo4j_knowledge_{datetime.now().strftime('%Y%m%d')}.xlsx"
        return Response(
            data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    except Exception as e:
        logger.error(f"[Admin] Export failed: {e}")
        raise HTTPException(500, f"导出失败: {e}")


@router.post("/graph/import")
async def import_neo4j(file: UploadFile = File(...)):
    """从 Excel 文件全量覆盖导入到 Neo4j。"""
    from src.services.neo4j_export_service import import_from_excel
    if not file.filename.endswith(".xlsx"):
        raise HTTPException(400, "仅支持 .xlsx 格式")
    try:
        content = await file.read()
        result = import_from_excel(content)
        return result
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logger.error(f"[Admin] Import failed: {e}")
        raise HTTPException(500, f"导入失败: {e}")


@router.post("/graph/backup")
async def backup_neo4j():
    """创建 Neo4j 数据备份。"""
    from src.services.neo4j_export_service import backup
    try:
        return backup()
    except Exception as e:
        logger.error(f"[Admin] Backup failed: {e}")
        raise HTTPException(500, f"备份失败: {e}")


@router.get("/graph/backups")
async def list_neo4j_backups():
    """列出所有 Neo4j 备份文件。"""
    from src.services.neo4j_export_service import list_backups
    return list_backups()


class RestoreBody(BaseModel):
    filename: str


@router.post("/graph/restore")
async def restore_neo4j(body: RestoreBody):
    """从备份文件恢复 Neo4j 数据。"""
    from src.services.neo4j_export_service import restore
    try:
        return restore(body.filename)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except Exception as e:
        logger.error(f"[Admin] Restore failed: {e}")
        raise HTTPException(500, f"恢复失败: {e}")


# ─── Metrics ──────────────────────────────────────────────────────────────

import yaml


def _list_metrics(category: str) -> list[dict]:
    """列出指定分类下的所有指标文件。"""
    metrics_dir = METRICS_DIR / category
    if not metrics_dir.exists():
        return []
    files = []
    for f in sorted(metrics_dir.iterdir()):
        if f.is_file() and f.suffix in (".yaml", ".yml"):
            stat = f.stat()
            # Load metrics from file to get count
            try:
                with open(f, encoding="utf-8") as fp:
                    data = yaml.safe_load(fp) or []
                metric_count = len(data) if isinstance(data, list) else 0
            except Exception:
                metric_count = 0
            files.append({
                "name": f.stem,
                "filename": f.name,
                "size": stat.st_size,
                "modified": stat.st_mtime,
                "metric_count": metric_count,
            })
    return files


def _read_metrics_file(category: str, name: str) -> list[dict]:
    """读取指标文件内容，返回指标列表。"""
    metrics_dir = METRICS_DIR / category
    # Try .yaml and .yml extensions
    for ext in (".yaml", ".yml"):
        path = metrics_dir / f"{name}{ext}"
        if path.exists():
            with open(path, encoding="utf-8") as fp:
                data = yaml.safe_load(fp)
            return data if isinstance(data, list) else []
    raise HTTPException(404, f"指标文件 '{name}' 不存在")


def _save_metrics_file(category: str, name: str, data: list[dict]):
    """保存指标文件。"""
    metrics_dir = METRICS_DIR / category
    metrics_dir.mkdir(parents=True, exist_ok=True)
    path = metrics_dir / f"{name}.yaml"
    with open(path, "w", encoding="utf-8") as fp:
        yaml.dump(data, fp, allow_unicode=True, default_flow_style=False, sort_keys=False)


@router.get("/metrics")
async def list_all_metrics():
    """列出所有指标分类和文件。"""
    return {
        "basic": _list_metrics("basic"),
        "composite": _list_metrics("composite"),
    }


@router.get("/metrics/{category}")
async def list_metrics_by_category(category: str):
    """列出指定分类下的指标文件。"""
    if category not in ("basic", "composite"):
        raise HTTPException(400, "分类必须是 'basic' 或 'composite'")
    return _list_metrics(category)


@router.get("/metrics/{category}/{name}")
async def get_metrics_file(category: str, name: str):
    """读取指标文件内容。"""
    if category not in ("basic", "composite"):
        raise HTTPException(400, "分类必须是 'basic' 或 'composite'")
    data = _read_metrics_file(category, name)
    return {"category": category, "name": name, "metrics": data}


class MetricsFileBody(BaseModel):
    metrics: list[dict]


@router.post("/metrics/{category}/{name}")
async def create_metrics_file(category: str, name: str, body: MetricsFileBody):
    """创建新的指标文件。"""
    if category not in ("basic", "composite"):
        raise HTTPException(400, "分类必须是 'basic' 或 'composite'")
    metrics_dir = METRICS_DIR / category
    metrics_dir.mkdir(parents=True, exist_ok=True)
    path = metrics_dir / f"{name}.yaml"
    if path.exists():
        raise HTTPException(409, f"指标文件 '{name}' 已存在")
    _save_metrics_file(category, name, body.metrics)
    return {"ok": True, "name": name}


@router.put("/metrics/{category}/{name}")
async def update_metrics_file(category: str, name: str, body: MetricsFileBody):
    """更新指标文件内容。"""
    if category not in ("basic", "composite"):
        raise HTTPException(400, "分类必须是 'basic' 或 'composite'")
    # Check if file exists
    metrics_dir = METRICS_DIR / category
    exists = False
    for ext in (".yaml", ".yml"):
        if (metrics_dir / f"{name}{ext}").exists():
            exists = True
            break
    if not exists:
        raise HTTPException(404, f"指标文件 '{name}' 不存在")
    _save_metrics_file(category, name, body.metrics)
    return {"ok": True}


@router.delete("/metrics/{category}/{name}")
async def delete_metrics_file(category: str, name: str):
    """删除指标文件。"""
    if category not in ("basic", "composite"):
        raise HTTPException(400, "分类必须是 'basic' 或 'composite'")
    metrics_dir = METRICS_DIR / category
    deleted = False
    for ext in (".yaml", ".yml"):
        path = metrics_dir / f"{name}{ext}"
        if path.exists():
            path.unlink()
            deleted = True
    if not deleted:
        raise HTTPException(404, f"指标文件 '{name}' 不存在")
    return {"ok": True}


@router.post("/metrics/generate")
async def generate_metrics():
    """异步生成指标，返回任务 ID 供前端轮询。"""
    from src.services.metric_generator_service import get_metric_generator
    generator = get_metric_generator()
    task_id = await generator.generate_async()
    return {"ok": True, "task_id": task_id}


@router.get("/metrics/generate/status/{task_id}")
async def get_metrics_task_status(task_id: str):
    """查询指标生成任务状态。"""
    from src.services.task_progress import get_progress
    progress = get_progress()
    task = progress.get(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    return task


# ─── Prompts ───────────────────────────────────────────────────────────────

@router.get("/prompts")
async def list_prompts():
    if not PROMPTS_DIR.exists():
        return []
    return sorted(f.name for f in PROMPTS_DIR.iterdir() if f.is_file())


@router.get("/prompts/{name}")
async def get_prompt(name: str):
    path = PROMPTS_DIR / name
    if not path.exists():
        raise HTTPException(404, f"Prompt '{name}' not found")
    return {"name": name, "content": path.read_text(encoding="utf-8")}


class PromptBody(BaseModel):
    content: str


@router.put("/prompts/{name}")
async def save_prompt(name: str, body: PromptBody):
    path = PROMPTS_DIR / name
    if not path.exists():
        raise HTTPException(404, f"Prompt '{name}' not found")
    path.write_text(body.content, encoding="utf-8")
    return {"ok": True}


# ─── Business Scene & Prompt Generation ───────────────────────────────────

@router.post("/business/analyze")
async def analyze_business_scene():
    """分析业务场景（异步任务）。"""
    from src.services.business_analyzer import get_business_analyzer
    analyzer = get_business_analyzer()
    scene = await analyzer.analyze()
    return scene.model_dump()


@router.post("/prompts/generate")
async def generate_prompts(scene: dict):
    """根据业务场景生成 Prompt 文件。

    请求体为 BusinessScene 的 JSON 格式，可选 templates 字段指定要生成的模板列表。
    """
    from src.services.business_analyzer import BusinessScene
    from src.services.prompt_manager import get_prompt_manager

    templates = scene.pop("templates", None)
    business_scene = BusinessScene(**scene)
    manager = get_prompt_manager()

    # 先备份当前 prompt（仅备份要生成的模板）
    backup_path = manager.backup_current_prompts(templates)

    # 生成新的 prompt（仅生成选中的模板）
    results = manager.apply_scene(business_scene, templates)

    return {
        "ok": True,
        "backup_path": backup_path,
        "results": results,
    }


@router.get("/prompts/backups/list")
async def list_prompt_backups():
    """列出所有 prompt 备份。"""
    from src.services.prompt_manager import get_prompt_manager
    manager = get_prompt_manager()
    return manager.list_backups()


@router.post("/prompts/backups/restore")
async def restore_prompt_backup(body: dict):
    """从备份恢复 prompt 文件。"""
    from src.services.prompt_manager import get_prompt_manager
    backup_path = body.get("path")
    if not backup_path:
        raise HTTPException(400, "缺少备份路径")
    manager = get_prompt_manager()
    results = manager.restore_backup(backup_path)
    return {"ok": True, "results": results}
    path = PROMPTS_DIR / name
    if not path.exists():
        raise HTTPException(404, f"Prompt '{name}' not found")
    return {"name": name, "content": path.read_text(encoding="utf-8")}


class PromptBody(BaseModel):
    content: str


@router.put("/prompts/{name}")
async def save_prompt(name: str, body: PromptBody):
    path = PROMPTS_DIR / name
    if not path.exists():
        raise HTTPException(404, f"Prompt '{name}' not found")
    path.write_text(body.content, encoding="utf-8")
    return {"ok": True}


# ─── History ───────────────────────────────────────────────────────────────

@router.get("/history")
async def list_history(page: int = 1, page_size: int = 20, query: str | None = None):
    return _get_history().list(page=page, page_size=page_size, query=query)


@router.get("/history/{record_id}")
async def get_history(record_id: int):
    item = _get_history().get(record_id)
    if not item:
        raise HTTPException(404, "Record not found")
    return item


# ─── Config ────────────────────────────────────────────────────────────────

@router.get("/config")
async def get_config():
    s = get_settings()
    return {
        "llm_base_url": s.llm_base_url,
        "llm_model": s.llm_model,
        "llm_api_key": s.llm_api_key,
        "mysql_host": s.mysql_host,
        "mysql_port": s.mysql_port,
        "mysql_user": s.mysql_user,
        "mysql_password": s.mysql_password,
        "mysql_database": s.mysql_database,
        "redis_host": s.redis_host,
        "redis_port": s.redis_port,
        "robert_ner_service_url": s.robert_ner_service_url,
        "metric_retrieval_enabled": s.metric_retrieval_enabled,
        "embedding_base_url": s.embedding_base_url,
        "embedding_model": s.embedding_model,
        "embedding_api_key": s.embedding_api_key,
        "embedding_mode": s.embedding_mode,
    }


class ConfigBody(BaseModel):
    llm_base_url: str | None = None
    llm_model: str | None = None
    llm_api_key: str | None = None
    mysql_host: str | None = None
    mysql_port: int | None = None
    mysql_user: str | None = None
    mysql_password: str | None = None
    mysql_database: str | None = None
    redis_host: str | None = None
    redis_port: int | None = None
    robert_ner_service_url: str | None = None
    metric_retrieval_enabled: bool | None = None
    embedding_base_url: str | None = None
    embedding_model: str | None = None
    embedding_api_key: str | None = None
    embedding_mode: str | None = None


@router.put("/config")
async def save_config(body: ConfigBody):
    env_path = Path(__file__).parent.parent.parent / ".env"
    lines: list[str] = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    updates = {}
    for k, v in body.model_dump().items():
        if v is not None:
            env_key = k.upper()
            if isinstance(v, bool):
                updates[env_key] = "true" if v else "false"
            else:
                updates[env_key] = v

    # Check if embedding settings changed
    embedding_changed = any(k.startswith("EMBEDDING_") for k in updates)

    existing_keys = set()
    new_lines = []
    for line in lines:
        key = line.split("=", 1)[0].strip()
        if key.upper() in updates:
            new_lines.append(f"{key}={updates[key.upper()]}")
            existing_keys.add(key.upper())
        else:
            new_lines.append(line)
    for key, val in updates.items():
        if key not in existing_keys:
            new_lines.append(f"{key}={val}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    # Clear cached settings so next request picks up new values
    from config.settings import get_settings
    get_settings.cache_clear()

    # Clear embeddings cache if embedding settings changed
    if embedding_changed:
        cache_path = Path(__file__).parent.parent / "neo4j-graphrag" / "examples" / "data" / "embeddings_cache.json"
        if cache_path.exists():
            cache_path.unlink()
            logger.info("[Config] Cleared embeddings cache file due to embedding settings change")

        # Clear in-memory cache in services
        try:
            from src.services.graph_retrieval_service import GraphRetrievalService
            # Note: singleton will be recreated on next request
        except Exception:
            pass

    return {"ok": True}


@router.post("/config/test-db")
async def test_db():
    from src.services.db_service import DatabaseService
    try:
        db = DatabaseService()
        ok = db.test_connection()
        if ok:
            return {"ok": True, "message": "数据库连接正常"}
        raise HTTPException(500, "数据库连接失败")
    except Exception as e:
        raise HTTPException(500, f"数据库连接失败: {e}")


@router.post("/config/test-llm")
async def test_llm():
    import httpx
    settings = get_settings()
    base = settings.llm_base_url.rstrip("/")
    api_key = settings.llm_api_key or ""

    headers = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            # Try /models endpoint (OpenAI-compatible)
            resp = await client.get(f"{base}/models", headers=headers)
            if resp.status_code == 200:
                return {"ok": True, "message": "LLM 连接正常"}

            # If /models didn't work, the server may still be reachable
            # (Anthropic-compatible APIs don't have /models)
            # Check if the server itself is reachable
            resp = await client.get(base, headers=headers)
            if resp.status_code < 500:
                return {"ok": True, "message": "LLM 连接正常"}

            raise HTTPException(500, f"LLM 返回状态码 {resp.status_code}")
    except httpx.ConnectError as e:
        raise HTTPException(500, f"LLM 连接失败: {e}")


@router.post("/config/test-embedding")
async def test_embedding():
    try:
        from src.services.embedding_service import get_embedding_service
        svc = get_embedding_service()
        result = svc.embed_query("测试连接")
        if result and len(result) > 0:
            return {"ok": True, "message": f"Embedding 连接正常 (向量维度: {len(result)})"}
        raise HTTPException(500, "Embedding 返回空结果")
    except Exception as e:
        raise HTTPException(500, f"Embedding 连接失败: {e}")

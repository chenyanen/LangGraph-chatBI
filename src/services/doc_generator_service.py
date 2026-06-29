"""文档生成服务：从 DDL 文件自动生成业务文档。"""

import asyncio
import re
import uuid
from pathlib import Path
from datetime import datetime

from loguru import logger

from src.services.llm_service import get_llm

PROJECT_ROOT = Path(__file__).parent.parent.parent
DDL_DIR = PROJECT_ROOT / "data" / "ddl"
DOC_DIR = PROJECT_ROOT / "data" / "doc"
BACKUP_DIR = PROJECT_ROOT / "data" / "doc" / "backup"
EXAMPLE_DIR = PROJECT_ROOT / "data" / "example"


def backup_if_exists(doc_file: Path) -> bool:
    """如果文档文件已存在，备份到 backup 目录。返回是否执行了备份。"""
    if not doc_file.exists():
        return False
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_name = f"{doc_file.stem}_{timestamp}{doc_file.suffix}"
    backup_path = BACKUP_DIR / backup_name
    backup_path.write_text(doc_file.read_text(encoding="utf-8"), encoding="utf-8")
    logger.info(f"[DocGenerator] Backed up: {doc_file.name} -> {backup_path.name}")
    return True


class TaskStatus:
    """任务状态管理。"""
    def __init__(self):
        self.tasks: dict[str, dict] = {}

    def create(self, task_type: str, total: int) -> str:
        """创建新任务，返回任务 ID。"""
        task_id = str(uuid.uuid4())[:8]
        self.tasks[task_id] = {
            "id": task_id,
            "type": task_type,
            "status": "running",
            "total": total,
            "completed": 0,
            "success": 0,
            "failed": 0,
            "results": [],
            "created_at": datetime.now().isoformat(),
            "message": "",
        }
        return task_id

    def update(self, task_id: str, **kwargs):
        """更新任务状态。"""
        if task_id in self.tasks:
            self.tasks[task_id].update(kwargs)

    def get(self, task_id: str) -> dict | None:
        """获取任务状态。"""
        return self.tasks.get(task_id)

    def finish(self, task_id: str, success: bool = True, message: str = ""):
        """标记任务完成。"""
        if task_id in self.tasks:
            self.tasks[task_id]["status"] = "completed" if success else "failed"
            self.tasks[task_id]["message"] = message


# Global task status
task_status = TaskStatus()


class DocGeneratorService:
    """从 DDL 文件生成业务文档的服务。"""

    def __init__(self):
        self._example_doc: str | None = None

    def _load_example_doc(self) -> str:
        """加载示例文档内容。"""
        if self._example_doc is not None:
            return self._example_doc

        example_file = EXAMPLE_DIR / "twb_sp_so_fault_report_i-doc.docx"
        if not example_file.exists():
            logger.warning(f"[DocGenerator] Example doc not found: {example_file}")
            return ""

        try:
            from docx import Document
            doc = Document(str(example_file))
            self._example_doc = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
            return self._example_doc
        except ImportError:
            logger.error("[DocGenerator] python-docx not installed")
            return ""

    def _load_all_ddls(self) -> dict[str, str]:
        """加载所有 DDL 文件内容。"""
        ddls = {}
        if not DDL_DIR.exists():
            return ddls

        for f in sorted(DDL_DIR.iterdir()):
            if f.is_file() and f.suffix.lower() in (".txt", ".sql"):
                content = f.read_text(encoding="utf-8")
                # 提取表名
                table_name = self._extract_table_name(content)
                if table_name:
                    ddls[table_name] = content
                else:
                    # 使用文件名作为表名
                    ddls[f.stem] = content

        return ddls

    def _extract_table_name(self, ddl_content: str) -> str | None:
        """从 DDL 内容中提取表名。"""
        match = re.search(r'CREATE\s+TABLE\s+`?(\w+)`?', ddl_content, re.IGNORECASE)
        return match.group(1) if match else None

    async def generate_single_doc(self, target_table: str) -> str | None:
        """为单个表生成业务文档。"""
        # 加载所有 DDL
        all_ddls = self._load_all_ddls()
        if not all_ddls:
            logger.error("[DocGenerator] No DDL files found")
            return None

        # 查找目标表的 DDL
        target_ddl = None
        for table_name, ddl in all_ddls.items():
            if table_name == target_table or table_name.lower() == target_table.lower():
                target_ddl = ddl
                break

        if not target_ddl:
            # 尝试从文件名匹配
            ddl_file = DDL_DIR / f"{target_table}.txt"
            if ddl_file.exists():
                target_ddl = ddl_file.read_text(encoding="utf-8")
            else:
                logger.error(f"[DocGenerator] DDL not found for table: {target_table}")
                return None

        # 加载示例文档
        example_doc = self._load_example_doc()

        # 构建所有 DDL 的摘要（用于分析表间关系）
        all_ddls_summary = "\n\n".join([
            f"### 表: {name}\n{ddl[:500]}..." if len(ddl) > 500 else f"### 表: {name}\n{ddl}"
            for name, ddl in all_ddls.items()
        ])

        # 调用 LLM 生成文档
        return await self._call_llm(target_table, target_ddl, all_ddls_summary, example_doc)

    async def generate_all_docs_async(self) -> str:
        """异步批量生成所有表的业务文档，返回任务 ID。"""
        all_ddls = self._load_all_ddls()
        if not all_ddls:
            return None

        # 创建任务
        task_id = task_status.create("generate_docs", len(all_ddls))

        # 启动后台任务
        asyncio.create_task(self._run_generate_task(task_id, all_ddls))

        return task_id

    async def _run_generate_task(self, task_id: str, all_ddls: dict[str, str]):
        """执行文档生成任务。"""
        example_doc = self._load_example_doc()

        # 构建所有 DDL 的摘要
        all_ddls_summary = "\n\n".join([
            f"### 表: {name}\n{ddl[:500]}..." if len(ddl) > 500 else f"### 表: {name}\n{ddl}"
            for name, ddl in all_ddls.items()
        ])

        for table_name, ddl_content in all_ddls.items():
            logger.info(f"[DocGenerator] Generating doc for: {table_name}")
            try:
                doc_content = await self._call_llm(table_name, ddl_content, all_ddls_summary, example_doc)
                if doc_content:
                    # 保存文档（覆盖前备份已有文件）
                    doc_file = DOC_DIR / f"{table_name}.txt"
                    DOC_DIR.mkdir(parents=True, exist_ok=True)
                    backup_if_exists(doc_file)
                    doc_file.write_text(doc_content, encoding="utf-8")
                    task_status.update(task_id,
                        completed=task_status.get(task_id)["completed"] + 1,
                        success=task_status.get(task_id)["success"] + 1,
                        results=task_status.get(task_id)["results"] + [
                            {"table": table_name, "success": True, "message": "生成成功"}
                        ]
                    )
                    logger.info(f"[DocGenerator] Generated: {table_name}")
                else:
                    task_status.update(task_id,
                        completed=task_status.get(task_id)["completed"] + 1,
                        failed=task_status.get(task_id)["failed"] + 1,
                        results=task_status.get(task_id)["results"] + [
                            {"table": table_name, "success": False, "message": "LLM 返回空内容"}
                        ]
                    )
            except Exception as e:
                logger.error(f"[DocGenerator] Failed to generate {table_name}: {e}")
                task_status.update(task_id,
                    completed=task_status.get(task_id)["completed"] + 1,
                    failed=task_status.get(task_id)["failed"] + 1,
                    results=task_status.get(task_id)["results"] + [
                        {"table": table_name, "success": False, "message": str(e)}
                    ]
                )

        # 标记任务完成
        task = task_status.get(task_id)
        task_status.finish(task_id, success=True,
                          message=f"完成: {task['success']} 成功, {task['failed']} 失败")

    async def _call_llm(self, target_table: str, target_ddl: str, all_ddls_summary: str, example_doc: str) -> str | None:
        """调用 LLM 生成业务文档。"""
        from langchain_core.messages import HumanMessage

        prompt = f"""你是一个数据库文档专家。请根据以下信息，为目标表生成详细的业务文档。

## 目标表: {target_table}

## 目标表 DDL
```sql
{target_ddl}
```

## 所有相关表 DDL（用于分析表间关系）
{all_ddls_summary}

## 示例文档格式
{example_doc if example_doc else "请按以下格式生成：\n1. 表基本信息（表名、表定位、核心作用、数据粒度、数据有效性规则）\n2. 字段详细说明（字段名、数据类型、业务含义、取值规则）"}

## 要求
1. 生成"表基本信息"部分：表名、表定位、核心作用、数据粒度、数据有效性规则
2. 分析该表与其他表的关联关系（外键、业务逻辑关联）
3. 生成"字段详细说明"部分：每个字段的字段名、数据类型、业务含义、取值规则
4. 按业务分类组织字段说明
5. 输出纯文本格式（不要输出 JSON、不要输出 markdown 代码块标记）

请直接输出文档内容："""

        try:
            llm = get_llm(temperature=0.3)
            response = await llm.ainvoke([HumanMessage(content=prompt)])
            text = response.content if hasattr(response, "content") else str(response)

            # 清理可能的 markdown 代码块标记
            text = re.sub(r'^```\w*\n?', '', text, flags=re.MULTILINE)
            text = re.sub(r'\n?```$', '', text, flags=re.MULTILINE)
            text = text.strip()

            return text
        except Exception as e:
            logger.error(f"[DocGenerator] LLM call failed: {e}")
            return None


# Global singleton
_doc_generator: DocGeneratorService | None = None


def get_doc_generator() -> DocGeneratorService:
    """获取文档生成服务单例。"""
    global _doc_generator
    if _doc_generator is None:
        _doc_generator = DocGeneratorService()
    return _doc_generator


def get_task_status() -> TaskStatus:
    """获取任务状态管理器。"""
    return task_status

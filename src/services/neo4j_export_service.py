"""Neo4j 知识图谱数据导出/导入/备份/恢复服务。

Excel 格式：每个 DDL 表名作为一个 Sheet，Sheet 内分 4 个区段：
  [表信息] → [字段列表] → [索引] → [约束]
额外 Sheet：
  __Relationships__ — 表间关联关系（REFERENCES / SHARES_COLUMN）
  __Metadata__ — 导出元信息
"""

import io
from datetime import datetime
from pathlib import Path

import neo4j
from loguru import logger
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

from config.settings import get_settings

BACKUP_DIR = Path(__file__).parent.parent.parent / "data" / "neo4j_backups"

# 区段标题样式
_SECTION_FONT = Font(bold=True, size=11)
_SECTION_FILL = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")

# 区段标题文本
SEC_TABLE_INFO = "[表信息]"
SEC_COLUMNS = "[字段列表]"
SEC_INDEXES = "[索引]"
SEC_CONSTRAINTS = "[约束]"

# 关系 Sheet 列头
REL_HEADERS = ["type", "from_table", "from_column", "to_table", "to_column",
               "fk_name", "column_name", "comment"]


def _get_driver() -> neo4j.Driver:
    settings = get_settings()
    return neo4j.GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
        warn_notification_severity=None,
    )


def _join_list(val) -> str:
    """将 list 属性序列化为 | 分隔字符串。"""
    if val is None:
        return ""
    if isinstance(val, list):
        return "|".join(str(v) for v in val if v)
    return str(val)


def _split_list(val) -> list[str]:
    """将 | 分隔字符串还原为 list。"""
    if val is None or val == "":
        return [""]
    return [s.strip() for s in str(val).split("|") if s.strip()] or [""]


def _to_bool(val) -> bool:
    if val is None or val == "":
        return False
    return str(val).lower() in ("true", "1")


def _to_int(val) -> int:
    if val is None or val == "":
        return 0
    try:
        return int(val)
    except (ValueError, TypeError):
        return 0


def _str(val) -> str:
    if val is None:
        return ""
    return str(val)


def _write_section_header(ws, title: str):
    """写入带样式的区段标题行。"""
    cell = ws.cell(row=ws.max_row + 1, column=1, value=title)
    cell.font = _SECTION_FONT
    cell.fill = _SECTION_FILL
    # 填充整行背景
    for col in range(2, 7):
        c = ws.cell(row=cell.row, column=col)
        c.fill = _SECTION_FILL


def _find_section_rows(ws) -> dict[str, int]:
    """扫描 Sheet，返回每个区段标题所在的行号。"""
    sections = {}
    for row in ws.iter_rows(min_row=1, max_col=1, values_only=False):
        cell = row[0]
        if cell.value in (SEC_TABLE_INFO, SEC_COLUMNS, SEC_INDEXES, SEC_CONSTRAINTS):
            sections[cell.value] = cell.row
    return sections


# ─── Export ────────────────────────────────────────────────────────────────


def export_to_excel() -> bytes:
    """导出 Neo4j 全部数据为 .xlsx 文件，每个表一个 Sheet。"""
    driver = _get_driver()
    try:
        wb = Workbook()
        wb.remove(wb.active)

        with driver.session(database="neo4j") as session:
            # 查询所有表
            tables = list(session.run("MATCH (t:Table) RETURN t.name AS name, t.engine AS engine, t.comment AS comment"))
            table_names = [r["name"] for r in tables]

            # 预查询所有列、索引、约束（按表分组）
            all_columns = {}
            for r in session.run("MATCH (c:Column) RETURN c.name AS name, c.table AS table, c.data_type AS data_type, "
                                 "c.is_nullable AS is_nullable, c.default_value AS default_value, "
                                 "c.comment AS comment, c.ordinal_position AS ordinal_position "
                                 "ORDER BY c.table, c.ordinal_position"):
                all_columns.setdefault(r["table"], []).append(r)

            all_indexes = {}
            for r in session.run("MATCH (i:Index) RETURN i.name AS name, i.table AS table, i.is_unique AS is_unique, i.columns AS columns"):
                all_indexes.setdefault(r["table"], []).append(r)

            all_constraints = {}
            for r in session.run("MATCH (con:Constraint) RETURN con.name AS name, con.table AS table, con.type AS type, con.columns AS columns"):
                all_constraints.setdefault(r["table"], []).append(r)

            # 为每个表创建一个 Sheet
            for t in tables:
                table_name = t["name"]
                # Sheet 名最长 31 字符，截断处理
                sheet_name = table_name[:31]
                ws = wb.create_sheet(title=sheet_name)

                # ── 区段 1: 表信息 ──
                _write_section_header(ws, SEC_TABLE_INFO)
                ws.append(["属性", "值"])
                ws.append(["name", _str(table_name)])
                ws.append(["engine", _str(t["engine"])])
                ws.append(["comment", _join_list(t["comment"])])

                # ── 区段 2: 字段列表 ──
                _write_section_header(ws, SEC_COLUMNS)
                ws.append(["name", "data_type", "is_nullable", "default_value", "comment", "ordinal_position"])
                for c in all_columns.get(table_name, []):
                    ws.append([
                        _str(c["name"]),
                        _str(c["data_type"]),
                        str(c["is_nullable"]).lower() if c["is_nullable"] is not None else "false",
                        _str(c["default_value"]),
                        _str(c["comment"]),
                        c["ordinal_position"] if c["ordinal_position"] is not None else 0,
                    ])

                # ── 区段 3: 索引 ──
                indexes = all_indexes.get(table_name, [])
                if indexes:
                    _write_section_header(ws, SEC_INDEXES)
                    ws.append(["name", "is_unique", "columns"])
                    for idx in indexes:
                        ws.append([
                            _str(idx["name"]),
                            str(idx["is_unique"]).lower() if idx["is_unique"] is not None else "false",
                            _join_list(idx["columns"]),
                        ])

                # ── 区段 4: 约束 ──
                constraints = all_constraints.get(table_name, [])
                if constraints:
                    _write_section_header(ws, SEC_CONSTRAINTS)
                    ws.append(["name", "type", "columns"])
                    for con in constraints:
                        ws.append([
                            _str(con["name"]),
                            _str(con["type"]),
                            _join_list(con["columns"]),
                        ])

            # ── __Relationships__ Sheet ──
            ws_rel = wb.create_sheet(title="__Relationships__")
            ws_rel.append(REL_HEADERS)

            # REFERENCES 关系
            for r in session.run(
                "MATCH (t1:Table)-[r:REFERENCES]->(t2:Table) "
                "RETURN t1.name AS from_table, t2.name AS to_table, "
                "r.fk_name AS fk_name, r.from_column AS from_column, r.to_column AS to_column"
            ):
                ws_rel.append(["REFERENCES", r["from_table"], r["from_column"],
                               r["to_table"], r["to_column"], _str(r["fk_name"]), "", ""])

            # SHARES_COLUMN 关系
            for r in session.run(
                "MATCH (c1:Column)-[r:SHARES_COLUMN]->(c2:Column) "
                "MATCH (t1:Table)-[:HAS_COLUMN]->(c1) "
                "MATCH (t2:Table)-[:HAS_COLUMN]->(c2) "
                "RETURN t1.name AS from_table, c1.name AS from_column, "
                "t2.name AS to_table, c2.name AS to_column, "
                "r.column_name AS column_name, r.comment AS comment"
            ):
                ws_rel.append(["SHARES_COLUMN", r["from_table"], r["from_column"],
                               r["to_table"], r["to_column"], "", _str(r["column_name"]), _str(r["comment"])])

            # ── __Metadata__ Sheet ──
            ws_meta = wb.create_sheet(title="__Metadata__")
            ws_meta.append(["key", "value"])
            ws_meta.append(["export_time", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
            ws_meta.append(["table_count", len(table_names)])

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        logger.info(f"[Neo4jExport] Exported {len(table_names)} tables")
        return buf.getvalue()

    finally:
        driver.close()


# ─── Import ────────────────────────────────────────────────────────────────


def import_from_excel(file_bytes: bytes) -> dict:
    """从 .xlsx 文件全量覆盖导入到 Neo4j。"""
    wb = load_workbook(io.BytesIO(file_bytes), read_only=True)

    # 过滤出表 Sheet（排除 __ 开头的系统 Sheet）
    table_sheets = [s for s in wb.sheetnames if not s.startswith("__")]
    if not table_sheets:
        wb.close()
        raise ValueError("Excel 中没有找到表 Sheet")

    driver = _get_driver()
    try:
        with driver.session(database="neo4j") as session:
            # 清空 Neo4j
            session.run("MATCH (n) DETACH DELETE n")
            logger.info("[Neo4jImport] Cleared all Neo4j data")

            total_tables = 0
            total_columns = 0
            total_indexes = 0
            total_constraints = 0

            # 逐 Sheet 导入
            for sheet_name in table_sheets:
                ws = wb[sheet_name]
                sections = _find_section_rows(ws)

                # 解析表信息
                table_name = _str(sheet_name)  # 默认用 sheet 名
                engine = ""
                comment = [""]

                if SEC_TABLE_INFO in sections:
                    info_start = sections[SEC_TABLE_INFO] + 1  # 跳过标题行
                    for row in ws.iter_rows(min_row=info_start, max_col=2, values_only=True):
                        if not row[0] or str(row[0]).startswith("["):
                            break
                        key, val = _str(row[0]), _str(row[1]) if len(row) > 1 else ""
                        if key == "name":
                            table_name = val or sheet_name
                        elif key == "engine":
                            engine = val
                        elif key == "comment":
                            comment = _split_list(val)

                # 写入 Table 节点
                session.run(
                    "MERGE (t:Table {name: $name}) SET t.engine = $engine, t.comment = $comment",
                    name=table_name, engine=engine, comment=comment,
                )
                total_tables += 1

                # 解析字段列表
                if SEC_COLUMNS in sections:
                    col_start = sections[SEC_COLUMNS] + 2  # 跳过标题行 + 列头行
                    col_end = _next_section_row(sections, SEC_COLUMNS) or ws.max_row + 1
                    ordinal = 0
                    for row in ws.iter_rows(min_row=col_start, max_row=col_end - 1, max_col=6, values_only=True):
                        if not row[0]:
                            continue
                        col_name = _str(row[0])
                        data_type = _str(row[1]) if len(row) > 1 else ""
                        is_nullable = _to_bool(row[2]) if len(row) > 2 else False
                        default_value = _str(row[3]) if len(row) > 3 else ""
                        col_comment = _str(row[4]) if len(row) > 4 else ""
                        ordinal_pos = _to_int(row[5]) if len(row) > 5 else ordinal

                        session.run(
                            "MERGE (c:Column {name: $name, table: $table}) "
                            "SET c.data_type = $data_type, c.is_nullable = $is_nullable, "
                            "c.default_value = $default_value, c.comment = $comment, "
                            "c.ordinal_position = $ordinal_position",
                            name=col_name, table=table_name, data_type=data_type,
                            is_nullable=is_nullable, default_value=default_value,
                            comment=col_comment, ordinal_position=ordinal_pos,
                        )
                        total_columns += 1
                        ordinal += 1

                # 解析索引
                if SEC_INDEXES in sections:
                    idx_start = sections[SEC_INDEXES] + 2
                    idx_end = _next_section_row(sections, SEC_INDEXES) or ws.max_row + 1
                    for row in ws.iter_rows(min_row=idx_start, max_row=idx_end - 1, max_col=3, values_only=True):
                        if not row[0]:
                            continue
                        idx_name = _str(row[0])
                        is_unique = _to_bool(row[1]) if len(row) > 1 else False
                        columns = _split_list(row[2]) if len(row) > 2 else []

                        session.run(
                            "MERGE (i:Index {name: $name, table: $table}) "
                            "SET i.is_unique = $is_unique, i.columns = $columns",
                            name=idx_name, table=table_name, is_unique=is_unique, columns=columns,
                        )
                        total_indexes += 1

                # 解析约束
                if SEC_CONSTRAINTS in sections:
                    con_start = sections[SEC_CONSTRAINTS] + 2
                    con_end = (ws.max_row + 1)
                    for row in ws.iter_rows(min_row=con_start, max_row=con_end, max_col=3, values_only=True):
                        if not row[0]:
                            continue
                        con_name = _str(row[0])
                        con_type = _str(row[1]) if len(row) > 1 else ""
                        columns = _split_list(row[2]) if len(row) > 2 else []

                        session.run(
                            "MERGE (con:Constraint {name: $name, table: $table}) "
                            "SET con.type = $type, con.columns = $columns",
                            name=con_name, table=table_name, type=con_type, columns=columns,
                        )
                        total_constraints += 1

            # 重建内部关系（从节点属性推导）
            session.run(
                "MATCH (t:Table), (c:Column) WHERE c.table = t.name "
                "MERGE (t)-[:HAS_COLUMN]->(c)"
            )
            session.run(
                "MATCH (t:Table), (i:Index) WHERE i.table = t.name "
                "MERGE (t)-[:HAS_INDEX]->(i)"
            )
            session.run(
                "MATCH (i:Index) UNWIND i.columns AS col_name "
                "MATCH (c:Column {name: col_name, table: i.table}) "
                "MERGE (i)-[:INDEX_ON]->(c)"
            )
            session.run(
                "MATCH (t:Table), (con:Constraint) WHERE con.table = t.name "
                "MERGE (t)-[:HAS_CONSTRAINT]->(con)"
            )
            session.run(
                "MATCH (con:Constraint) UNWIND con.columns AS col_name "
                "MATCH (c:Column {name: col_name, table: con.table}) "
                "MERGE (con)-[:CONSTRAINT_ON]->(c)"
            )

            # 从 __Relationships__ Sheet 恢复外部关系
            rel_count = 0
            if "__Relationships__" in wb.sheetnames:
                ws_rel = wb["__Relationships__"]
                for row in ws_rel.iter_rows(min_row=2, values_only=True):
                    if not row or not row[0]:
                        continue
                    rel_type = _str(row[0])
                    from_table = _str(row[1]) if len(row) > 1 else ""
                    from_column = _str(row[2]) if len(row) > 2 else ""
                    to_table = _str(row[3]) if len(row) > 3 else ""
                    to_column = _str(row[4]) if len(row) > 4 else ""
                    fk_name = _str(row[5]) if len(row) > 5 else ""
                    column_name = _str(row[6]) if len(row) > 6 else ""
                    comment = _str(row[7]) if len(row) > 7 else ""

                    if not from_table or not to_table:
                        continue

                    if rel_type == "REFERENCES":
                        session.run(
                            "MATCH (a:Table {name: $from_table}) "
                            "MATCH (b:Table {name: $to_table}) "
                            "MERGE (a)-[r:REFERENCES]->(b) "
                            "SET r.fk_name = $fk_name, r.from_column = $from_column, r.to_column = $to_column",
                            from_table=from_table, to_table=to_table,
                            fk_name=fk_name, from_column=from_column, to_column=to_column,
                        )
                        rel_count += 1
                    elif rel_type == "SHARES_COLUMN":
                        session.run(
                            "MATCH (c1:Column {name: $from_col, table: $from_tbl}) "
                            "MATCH (c2:Column {name: $to_col, table: $to_tbl}) "
                            "MERGE (c1)-[r:SHARES_COLUMN]->(c2) "
                            "SET r.column_name = $col_name, r.comment = $comment",
                            from_col=from_column, from_tbl=from_table,
                            to_col=to_column, to_tbl=to_table,
                            col_name=column_name, comment=comment,
                        )
                        rel_count += 1

            # 创建查询索引
            session.run("CREATE INDEX IF NOT EXISTS FOR (t:Table) ON (t.name)")
            session.run("CREATE INDEX IF NOT EXISTS FOR (c:Column) ON (c.name)")
            session.run("CREATE INDEX IF NOT EXISTS FOR (c:Column) ON (c.table)")

        _clear_caches()

        stats = {
            "tables": total_tables,
            "columns": total_columns,
            "indexes": total_indexes,
            "constraints": total_constraints,
            "relationships": rel_count,
        }
        logger.info(f"[Neo4jImport] Imported {stats}")
        return {"ok": True, "stats": stats}

    finally:
        driver.close()
        wb.close()


def _next_section_row(sections: dict[str, int], current_section: str) -> int | None:
    """返回下一个区段的行号，用于确定当前区段的结束位置。"""
    section_order = [SEC_TABLE_INFO, SEC_COLUMNS, SEC_INDEXES, SEC_CONSTRAINTS]
    try:
        idx = section_order.index(current_section)
        for next_sec in section_order[idx + 1:]:
            if next_sec in sections:
                return sections[next_sec]
    except ValueError:
        pass
    return None


def _clear_caches():
    """清除相关缓存文件。"""
    cache_path = Path(__file__).parent.parent / "neo4j-graphrag" / "examples" / "data" / "embeddings_cache.json"
    if cache_path.exists():
        cache_path.unlink()
        logger.info("[Neo4jExport] Cleared embeddings cache")


# ─── Backup / Restore / List ───────────────────────────────────────────────


def backup() -> dict:
    """创建 Neo4j 数据备份。"""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"neo4j_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    filepath = BACKUP_DIR / filename

    data = export_to_excel()
    filepath.write_bytes(data)

    logger.info(f"[Neo4jBackup] Saved: {filepath}")
    return {"ok": True, "filename": filename, "size": len(data), "path": str(filepath)}


def list_backups() -> list[dict]:
    """列出所有备份文件。"""
    if not BACKUP_DIR.exists():
        return []
    files = []
    for f in sorted(BACKUP_DIR.iterdir(), reverse=True):
        if f.is_file() and f.suffix == ".xlsx":
            stat = f.stat()
            files.append({"filename": f.name, "size": stat.st_size, "modified": stat.st_mtime})
    return files


def restore(filename: str) -> dict:
    """从备份文件恢复 Neo4j 数据。"""
    filepath = BACKUP_DIR / filename
    if not filepath.exists():
        raise FileNotFoundError(f"备份文件 '{filename}' 不存在")
    return import_from_excel(filepath.read_bytes())

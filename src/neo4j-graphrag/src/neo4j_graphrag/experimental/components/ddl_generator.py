from __future__ import annotations

from typing import Any

import neo4j


def _query_table_metadata(
    table_names: list[str],
    driver: neo4j.Driver,
    neo4j_database: str | None = None,
) -> dict[str, Any]:
    """批量查询表的列、约束、关联关系、注释等元数据。"""
    with driver.session(database=neo4j_database) as session:
        col_rows = session.run(
            """
            MATCH (t:Table)-[:HAS_COLUMN]->(c:Column)
            WHERE t.name IN $tables
            RETURN t.name AS table_name, c.name AS col_name, c.data_type AS data_type,
                   c.is_nullable AS nullable, c.comment AS comment,
                   c.ordinal_position AS pos
            ORDER BY t.name, c.ordinal_position
            """,
            tables=table_names,
        )
        cols_by_table: dict[str, list[dict]] = {}
        for r in col_rows:
            cols_by_table.setdefault(r["table_name"], []).append(dict(r))

        con_rows = session.run(
            """
            MATCH (t:Table)-[:HAS_CONSTRAINT]->(con:Constraint)
            WHERE t.name IN $tables
            RETURN t.name AS table_name, con.type AS con_type, con.columns AS con_cols
            """,
            tables=table_names,
        )
        cons_by_table: dict[str, list[dict]] = {}
        for r in con_rows:
            cons_by_table.setdefault(r["table_name"], []).append(dict(r))

        rel_rows = session.run(
            """
            MATCH (c1:Column)-[:SHARES_COLUMN]->(c2:Column)
            MATCH (t1:Table)-[:HAS_COLUMN]->(c1)
            MATCH (t2:Table)-[:HAS_COLUMN]->(c2)
            WHERE t1.name IN $tables AND t2.name IN $tables AND t1.name < t2.name
            RETURN t1.name AS table1, t2.name AS table2,
                   collect(c1.name) AS shared_columns, count(*) AS shared_count
            ORDER BY shared_count DESC
            """,
            tables=table_names,
        )
        rels: list[dict] = [dict(r) for r in rel_rows]
        rels_by_table: dict[str, list[dict]] = {}
        for rel in rels:
            rels_by_table.setdefault(rel["table1"], []).append(rel)
            rels_by_table.setdefault(rel["table2"], []).append(rel)

        comment_rows = session.run(
            "MATCH (t:Table) WHERE t.name IN $tables "
            "RETURN t.name AS name, t.comment AS comment",
            tables=table_names,
        )
        comments: dict[str, str] = {}
        for r in comment_rows:
            c = r["comment"]
            comments[r["name"]] = "；".join(c) if isinstance(c, list) and c else (c or "")

    return {
        "cols": cols_by_table,
        "cons": cons_by_table,
        "rels": rels,
        "rels_by_table": rels_by_table,
        "comments": comments,
    }


def generate_ddl_with_relations(
    table_names: list[str],
    driver: neo4j.Driver,
    neo4j_database: str | None = None,
) -> list[str]:
    """为传入的表列表生成包含关联关系注释的 CREATE TABLE DDL。

    Returns:
        按 table_names 顺序返回每张表的 DDL 字符串列表。
    """
    meta = _query_table_metadata(table_names, driver, neo4j_database)
    cols_by_table = meta["cols"]
    cons_by_table = meta["cons"]
    rels_by_table = meta["rels_by_table"]
    comments = meta["comments"]

    ddl_list: list[str] = []
    for tname in table_names:
        table_comment = comments.get(tname, "")
        header = f"-- {table_comment}" if table_comment else ""

        lines: list[str] = []
        for c in cols_by_table.get(tname, []):
            nullable = "NULL" if c["nullable"] else "NOT NULL"
            cmt = f" -- {c['comment']}" if c["comment"] else ""
            lines.append(f"    {c['col_name']} {c['data_type']} {nullable}{cmt}")

        for con in cons_by_table.get(tname, []):
            if con["con_type"] == "PRIMARY_KEY":
                pk = con["con_cols"] if isinstance(con["con_cols"], list) else [con["con_cols"]]
                lines.append(f"    PRIMARY KEY ({', '.join(pk)})")
            elif con["con_type"] == "UNIQUE":
                uq = con["con_cols"] if isinstance(con["con_cols"], list) else [con["con_cols"]]
                lines.append(f"    UNIQUE ({', '.join(uq)})")

        rel_lines: list[str] = []
        for rel in rels_by_table.get(tname, []):
            other = rel["table2"] if rel["table1"] == tname else rel["table1"]
            cols_preview = rel["shared_columns"][:5]
            suffix = "..." if rel["shared_count"] > 5 else ""
            rel_lines.append(
                f"    -- <-> {other} (共享列: {', '.join(cols_preview)}{suffix}, 共{rel['shared_count']}个)"
            )

        parts = []
        if header:
            parts.append(header)
        parts.append(f"CREATE TABLE {tname} (")
        parts.append(",\n".join(lines))
        if rel_lines:
            parts.append(");")
            parts.append("")
            parts.append("-- 关联表:")
            parts.extend(rel_lines)
            ddl = "\n".join(parts)
        else:
            ddl = "\n".join(parts) + "\n);"

        ddl_list.append(ddl)

    return ddl_list


def build_sql_context(
    table_names: list[str],
    driver: neo4j.Driver,
    neo4j_database: str | None = None,
) -> str:
    """构建适合 LLM 生成 SQL 的结构化上下文。

    包含: 表描述 + DDL（紧凑格式）+ 表间 JOIN 路径。
    """
    meta = _query_table_metadata(table_names, driver, neo4j_database)
    cols_by_table = meta["cols"]
    cons_by_table = meta["cons"]
    rels = meta["rels"]
    comments = meta["comments"]

    sections: list[str] = []

    # ── 每张表的 DDL ──
    for i, tname in enumerate(table_names, start=1):
        table_comment = comments.get(tname, "")
        col_comment = f" ({table_comment})" if table_comment else ""

        sep = "=" * 60
        sections.append(f"-- {sep}")
        sections.append(f"-- 表{i}: {tname}{col_comment}")
        if table_comment:
            sections.append(f"-- 用途: {table_comment}")
        sections.append(f"-- {sep}")

        lines: list[str] = []
        for c in cols_by_table.get(tname, []):
            nullable = " NOT NULL" if not c["nullable"] else ""
            cmt = f"      -- {c['comment']}" if c["comment"] else ""
            lines.append(f"    {c['col_name']} {c['data_type']}{nullable},{cmt}")

        for con in cons_by_table.get(tname, []):
            if con["con_type"] == "PRIMARY_KEY":
                pk = con["con_cols"] if isinstance(con["con_cols"], list) else [con["con_cols"]]
                lines.append(f"    PRIMARY KEY ({', '.join(pk)})")
            elif con["con_type"] == "UNIQUE":
                uq = con["con_cols"] if isinstance(con["con_cols"], list) else [con["con_cols"]]
                lines.append(f"    UNIQUE ({', '.join(uq)})")

        sections.append(f"CREATE TABLE {tname} (")
        sections.append("\n".join(lines))
        sections.append(");")
        sections.append("")

    # ── 表间关联关系 (JOIN 路径) ──
    if rels:
        sep = "=" * 60
        sections.append(f"-- {sep}")
        sections.append("-- 表间关联关系 (JOIN 路径)")
        sections.append(f"-- {sep}")

        for rel in rels:
            t1, t2 = rel["table1"], rel["table2"]
            shared = rel["shared_columns"]
            count = rel["shared_count"]
            join_cols = shared[:5]
            join_cond = ", ".join(f"{c} = {c}" for c in join_cols)
            more = f" 等共{count}个" if count > 5 else f" 共{count}个"
            sections.append(f"-- {t1} <-> {t2}")
            sections.append(f"--   JOIN 条件: {join_cond}")
            sections.append(f"--   共享列: {', '.join(join_cols)}{more}")
            sections.append("")

    return "\n".join(sections)

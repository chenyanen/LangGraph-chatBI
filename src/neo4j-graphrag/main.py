"""NER + Dense 双路并行图检索 SQL 生成主程序

流程:
  用户问题 ──┬── NER 实体提取 → Neo4j 表检索 ──┐
             └── bge-m3 语义相似度 → 列匹配表检索 ──┤
                                                     ├── 重排 → Top K
                                                        → 表间关联关系
                                                        → LLM 生成 SQL

用法:
  python main.py "昆明市截至2024年6月1日12时220kV覆冰线路有多少条"
  python main.py "广东电网覆冰情况" --gen-sql
  python main.py --interactive --gen-sql
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from dataclasses import dataclass

import neo4j

from neo4j_graphrag.embeddings.http_embedder import HTTPEmbedder
from neo4j_graphrag.experimental.components.entity_subgraph_retriever import (
    EntitySubgraphRetriever,
)
from neo4j_graphrag.experimental.components.ner_query_extractor import NERQueryExtractor
from neo4j_graphrag.experimental.components.semantic_table_retriever import (
    SemanticTableRetriever,
)
from neo4j_graphrag.experimental.components.table_relation_retriever import (
    TableRelationRetriever,
)
from neo4j_graphrag.experimental.components.ddl_generator import build_sql_context
from neo4j_graphrag.experimental.components.reranker import ResultReranker
from neo4j_graphrag.experimental.components.types import RetrieverResultModel
from neo4j_graphrag.generation.prompts import SQLGenerationTemplate
from neo4j_graphrag.llm import AnthropicLLM

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))
from loguru import logger


@dataclass
class Config:
    ner_url: str = "http://127.0.0.1:19101/predict"
    embed_url: str = "http://127.0.0.1:19101/bge/embedding"
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "neo4j123456"
    llm_model: str = "mimo-v2.5-pro"
    top_k: int = 8
    api_key: str = ""
    base_url: str = ""
    reranker_top_k: int = 5
    retrieval_mode: str = "both"  # "both" | "ner" | "dense"


async def run_pipeline(query_text: str, cfg: Config, gen_sql: bool = False) -> str:
    """执行 NER + Dense 双路并行检索 → 重排 → 表间关系 → SQL 生成。"""

    driver = neo4j.GraphDatabase.driver(
        cfg.neo4j_uri, auth=(cfg.neo4j_user, cfg.neo4j_password)
    )

    try:
        # ── Step 1: NER 和 Dense 并行执行 ──
        logger.info(f"问题: {query_text}")
        logger.info("=" * 80)

        async def ner_path():
            ner = NERQueryExtractor(url=cfg.ner_url)
            try:
                entities = await ner.run(query_text)
            finally:
                await ner.close()
            if not entities.entities:
                return RetrieverResultModel(items=[], source="ner")
            entity_types = list(set(entities.entity_types.values()))
            logger.info(f"  [NER] 实体: {entities.entities}, 类型: {entity_types}")
            retriever = EntitySubgraphRetriever(driver=driver, top_k=cfg.top_k + 2)
            result = await retriever.run(entities)
            names = [item.metadata.get("table_name", "") for item in result.items]
            logger.info(f"  [NER] 匹配表: {names}")
            return result

        async def semantic_path():
            embedder = HTTPEmbedder(url=cfg.embed_url)
            try:
                retriever = SemanticTableRetriever(
                    driver=driver, embedder=embedder, top_k=cfg.top_k,
                    cache_path="examples/data/embeddings_cache.json",
                )
                result = await retriever.run(query_text)
                names = [item.metadata.get("table_name", "") for item in result.items]
                logger.info(f"  [Dense] 匹配表: {names}")
                return result
            finally:
                embedder.close()

        # 根据模式决定执行哪些路径
        if cfg.retrieval_mode == "both":
            ner_result, semantic_result = await asyncio.gather(
                ner_path(), semantic_path()
            )
        elif cfg.retrieval_mode == "ner":
            ner_result = await ner_path()
            semantic_result = RetrieverResultModel(items=[], source="dense")
        else:  # dense
            ner_result = RetrieverResultModel(items=[], source="ner")
            semantic_result = await semantic_path()

        # ── Step 2: 重排 ──
        if not ner_result.items and not semantic_result.items:
            logger.info("未找到相关表")
            return ""

        reranker = ResultReranker(
            source_weights={"ner": 0.4, "dense": 0.6},
            top_k=cfg.reranker_top_k,
        )
        merged = await reranker.run(ner_result, semantic_result, query_text=query_text)

        merged_names = []
        logger.info(f"\n检索结果 ({len(merged.items)} 张表):")
        for i, item in enumerate(merged.items, 1):
            name = item.metadata.get("table_name")
            merged_names.append(name)
            hits = item.metadata.get("hit_count", 1)
            score = item.metadata.get("rerank_score", 0)
            logger.info(f"  {i}. {name}  (命中{hits}次, 得分={score:.3f})")

        # # ── Step 3: 查询表间关联关系 + 构建结构化上下文 ──
        # relation_retriever = TableRelationRetriever(driver=driver)
        # relation_result = await relation_retriever.run(merged_names)
        # if relation_result.relations:
        #     logger.info(f"\n表间关联关系 ({len(relation_result.relations)} 对):")
        #     for rel in relation_result.relations:
        #         cols_preview = rel["shared_columns"][:5]
        #         suffix = "..." if rel["shared_count"] > 5 else ""
        #         logger.info(f"  {rel['table1']} <-> {rel['table2']}: "
        #               f"{', '.join(cols_preview)}{suffix} (共{rel['shared_count']}个)")

        # 构建结构化上下文（DDL + 表描述 + JOIN 路径）
        context = build_sql_context(merged_names, driver)
        logger.info(f"\n{'=' * 80}")
        logger.info("传给 LLM 的上下文:")
        logger.info('=' * 80)
        logger.info(context)

        # ── Step 4: 生成 SQL（可选）──
        if gen_sql and merged_names:
            logger.info(f"\n生成 SQL...")
            api_key = (
                cfg.api_key
                or os.environ.get("ANTHROPIC_API_KEY")
                or os.environ.get("ANTHROPIC_AUTH_TOKEN")
            )
            if not api_key:
                logger.info("  错误: 未找到 API Key，请通过 --api-key 或环境变量设置")
                logger.info(f"  (cfg.api_key={repr(cfg.api_key)}, "
                      f"ANTHROPIC_API_KEY={repr(os.environ.get('ANTHROPIC_API_KEY'))}, "
                      f"ANTHROPIC_AUTH_TOKEN={repr(os.environ.get('ANTHROPIC_AUTH_TOKEN'))})")
                return ""
            base_url = cfg.base_url or os.environ.get("ANTHROPIC_BASE_URL")
            llm_kwargs: dict = {"api_key": api_key}
            if base_url:
                llm_kwargs["base_url"] = base_url

            template = SQLGenerationTemplate()
            prompt = template.format(query_text=query_text, context=context)

            from neo4j_graphrag.types import LLMMessage
            llm = AnthropicLLM(
                model_name=cfg.llm_model,
                model_params={"max_tokens": 2048, "thinking": {"type": "disabled"}},
                **llm_kwargs,
            )
            messages = [
                LLMMessage(role="system", content=template.system_instructions),
                LLMMessage(role="user", content=prompt),
            ]
            response = await llm.ainvoke(messages)
            logger.info(f"\nSQL:\n{response.content}")

    finally:
        driver.close()

    return ""


def main():
    default = Config()
    parser = argparse.ArgumentParser(description="NER + Dense 双路并行图检索 SQL 生成")
    parser.add_argument("query", nargs="?", help="用户问题")
    parser.add_argument("--interactive", "-i", action="store_true", help="交互模式")
    parser.add_argument("--ner-url", default=default.ner_url, help="NER API 地址")
    parser.add_argument("--embed-url", default=default.embed_url, help="Embedding API 地址")
    parser.add_argument("--neo4j-uri", default=default.neo4j_uri, help="Neo4j 连接地址")
    parser.add_argument("--neo4j-user", default=default.neo4j_user, help="Neo4j 用户名")
    parser.add_argument("--neo4j-password", default=default.neo4j_password, help="Neo4j 密码")
    parser.add_argument("--model", default=default.llm_model, help="LLM 模型名称")
    parser.add_argument("--top-k", type=int, default=default.top_k, help="返回表数量")
    parser.add_argument("--reranker-top-k", type=int, default=default.reranker_top_k, help="重排保留表数量")
    parser.add_argument("--mode", default=default.retrieval_mode, choices=["both", "ner", "dense"],
                        help="检索模式: both=双路并行, ner=仅NER, dense=仅语义")
    parser.add_argument("--gen-sql", action="store_true", help="调用 LLM 生成 SQL")
    parser.add_argument("--api-key", default="", help="Anthropic API Key")
    parser.add_argument("--base-url", default="", help="Anthropic API Base URL")
    args = parser.parse_args()

    cfg = Config(
        ner_url=args.ner_url,
        embed_url=args.embed_url,
        neo4j_uri=args.neo4j_uri,
        neo4j_user=args.neo4j_user,
        neo4j_password=args.neo4j_password,
        llm_model=args.model,
        top_k=args.top_k,
        reranker_top_k=args.reranker_top_k,
        api_key=args.api_key,
        base_url=args.base_url,
        retrieval_mode=args.mode,
    )

    if args.interactive:
        logger.info("=== NER + Dense 双路并行图检索 SQL 生成 (输入 q 退出) ===")
        while True:
            query = input("\n请输入问题: ").strip()
            if query.lower() in ("q", "quit", "exit"):
                break
            if not query:
                continue
            asyncio.run(run_pipeline(query, cfg, gen_sql=args.gen_sql))
    elif args.query:
        asyncio.run(run_pipeline(args.query, cfg, gen_sql=args.gen_sql))
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()

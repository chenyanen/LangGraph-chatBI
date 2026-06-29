"""SQL 模板对混合检索匹配服务：jieba 关键词 + 向量相似度。"""

import re
from pathlib import Path

import jieba
import numpy as np
from loguru import logger

from config.settings import get_settings
from src.services.sql_pair_service import get_sql_pair_service
from src.services.embedding_service import get_embedding_service


class SqlMatchService:
    """SQL 模板对的混合检索匹配服务。

    匹配策略：
    - 关键词路径：jieba 分词 → 提取关键词 → 与模板 question 分词结果做交集匹配
    - 向量路径：query embedding → 与模板 question embeddings 做余弦相似度
    - 融合得分：keyword_score * 0.4 + vector_score * 0.6
    """

    def __init__(self):
        self._embedding_service = get_embedding_service()
        self._pairs: list[dict] = []
        self._keywords: list[set] = []  # 每个模板的关键词集合
        self._embeddings: list[list[float]] = []  # 每个模板的向量
        self._loaded = False

    def build_index(self):
        """构建关键词索引 + 向量索引。"""
        svc = get_sql_pair_service()
        self._pairs = svc.load_all()

        if not self._pairs:
            self._keywords = []
            self._embeddings = []
            self._loaded = True
            logger.info("[SqlMatchService] No SQL pairs found, index empty")
            return

        # 构建关键词索引
        self._keywords = []
        for pair in self._pairs:
            words = set(jieba.cut(pair["question"]))
            # 过滤停用词和短词
            words = {w.strip() for w in words if len(w.strip()) > 1}
            self._keywords.append(words)

        # 构建向量索引
        try:
            questions = [p["question"] for p in self._pairs]
            self._embeddings = self._embedding_service.embed_batch(questions)
            logger.info(f"[SqlMatchService] Built embeddings for {len(questions)} SQL pairs")
        except Exception as e:
            logger.warning(f"[SqlMatchService] Failed to build embeddings: {e}, keyword-only mode")
            self._embeddings = [[] for _ in self._pairs]

        self._loaded = True
        logger.info(f"[SqlMatchService] Index built: {len(self._pairs)} SQL pairs")

    def _ensure_loaded(self):
        if not self._loaded:
            self.build_index()

    def match(self, query: str, top_k: int = 3, threshold: float = 0.7) -> list[dict]:
        """混合检索匹配。

        Args:
            query: 用户查询文本
            top_k: 返回的最大结果数
            threshold: 最低融合得分阈值

        Returns:
            匹配结果列表，每项包含 question, template_sql, score, keyword_score, vector_score
        """
        self._ensure_loaded()

        if not self._pairs:
            return []

        # 关键词匹配得分
        query_words = set(jieba.cut(query))
        query_words = {w.strip() for w in query_words if len(w.strip()) > 1}

        keyword_scores = []
        for pair_words in self._keywords:
            if not query_words or not pair_words:
                keyword_scores.append(0.0)
            else:
                intersection = query_words & pair_words
                union = query_words | pair_words
                keyword_scores.append(len(intersection) / len(union) if union else 0.0)

        # 向量相似度得分
        vector_scores = []
        if self._embeddings and self._embeddings[0]:
            try:
                query_vec = np.array(self._embedding_service.embed_query(query))
                for emb in self._embeddings:
                    pair_vec = np.array(emb)
                    cos_sim = np.dot(query_vec, pair_vec) / (
                        np.linalg.norm(query_vec) * np.linalg.norm(pair_vec) + 1e-10
                    )
                    vector_scores.append(float(cos_sim))
            except Exception as e:
                logger.warning(f"[SqlMatchService] Vector matching failed: {e}")
                vector_scores = [0.0] * len(self._pairs)
        else:
            vector_scores = [0.0] * len(self._pairs)

        # 融合得分
        results = []
        for i, pair in enumerate(self._pairs):
            kw_score = keyword_scores[i]
            vec_score = vector_scores[i]
            # 如果向量不可用，关键词权重提升
            if not self._embeddings or not self._embeddings[0]:
                combined = kw_score
            else:
                combined = kw_score * 0.4 + vec_score * 0.6

            if combined >= threshold:
                results.append({
                    "question": pair["question"],
                    "template_sql": pair["template_sql"],
                    "score": round(combined, 4),
                    "keyword_score": round(kw_score, 4),
                    "vector_score": round(vec_score, 4),
                })

        results.sort(key=lambda x: x["score"], reverse=True)

        return results[:top_k]

    def invalidate_cache(self):
        """清除缓存，下次匹配时重新构建索引。"""
        self._loaded = False
        self._pairs = []
        self._keywords = []
        self._embeddings = []
        logger.info("[SqlMatchService] Cache invalidated")


# 全局单例
_sql_match_service: SqlMatchService | None = None


def get_sql_match_service() -> SqlMatchService:
    """获取 SQL 匹配服务单例。"""
    global _sql_match_service
    if _sql_match_service is None:
        _sql_match_service = SqlMatchService()
    return _sql_match_service

"""指标检索服务：加载指标定义、计算 embedding、语义检索。"""

import os
from pathlib import Path
from loguru import logger

import yaml
import numpy as np

from src.services.embedding_service import get_embedding_service

PROJECT_ROOT = Path(__file__).parent.parent.parent
METRICS_DIR = PROJECT_ROOT / "data" / "metrics"


class Metric:
    """单个指标定义。"""

    def __init__(self, data: dict, category: str, file_name: str):
        self.name: str = data.get("name", "")
        self.description: str = data.get("description", "")
        self.formula: str = data.get("formula", "")
        self.unit: str = data.get("unit", "")
        self.dimensions: list[str] = data.get("dimensions", [])
        self.category: str = category  # "basic" or "composite"
        self.file_name: str = file_name

        # Basic metric fields
        self.table: str = data.get("table", "")
        self.conditions: list[str] = data.get("conditions", [])

        # Composite metric fields
        self.dependencies: list[str] = data.get("dependencies", [])

    def to_context(self) -> str:
        """转换为 SQL 生成 prompt 中的上下文文本。"""
        lines = [f"- {self.name}：{self.description}"]
        if self.category == "basic":
            lines.append(f"  公式：{self.formula}")
            if self.table:
                lines.append(f"  数据表：{self.table}")
            if self.conditions:
                lines.append(f"  筛选条件：{' AND '.join(self.conditions)}")
        else:
            lines.append(f"  公式：{self.formula}")
            if self.dependencies:
                lines.append(f"  依赖指标：{', '.join(self.dependencies)}")
        if self.unit:
            lines.append(f"  单位：{self.unit}")
        if self.dimensions:
            lines.append(f"  维度：{', '.join(self.dimensions)}")
        return "\n".join(lines)

    def __repr__(self):
        return f"Metric({self.name}, {self.category})"


class MetricService:
    """指标管理服务：加载、缓存、检索。"""

    def __init__(self):
        self._metrics: list[Metric] = []
        self._embeddings: np.ndarray | None = None
        self._embedding_service = get_embedding_service()
        self._loaded = False

    def _load_metrics(self):
        """从 YAML 文件加载所有指标。"""
        if self._loaded:
            return

        self._metrics = []
        for category in ("basic", "composite"):
            category_dir = METRICS_DIR / category
            if not category_dir.exists():
                continue
            for f in sorted(category_dir.iterdir()):
                if f.is_file() and f.suffix in (".yaml", ".yml"):
                    try:
                        with open(f, encoding="utf-8") as fp:
                            data = yaml.safe_load(fp)
                        if isinstance(data, list):
                            for item in data:
                                self._metrics.append(Metric(item, category, f.stem))
                    except Exception as e:
                        logger.warning(f"[MetricService] Failed to load {f}: {e}")

        logger.info(f"[MetricService] Loaded {len(self._metrics)} metrics from {METRICS_DIR}")
        self._loaded = True

    def get_all_metrics(self) -> list[Metric]:
        """获取所有指标。"""
        self._load_metrics()
        return self._metrics

    def get_metrics_context(self, metric_names: list[str]) -> str:
        """根据指标名称列表，返回格式化的上下文文本。"""
        self._load_metrics()
        name_set = set(metric_names)
        matched = [m for m in self._metrics if m.name in name_set]
        if not matched:
            return ""
        return "\n".join(m.to_context() for m in matched)

    async def retrieve(self, query: str, top_k: int = 3) -> list[Metric]:
        """语义检索：根据用户问题检索最相关的指标。"""
        logger.info(f"[MetricService] Retrieving metrics for: {query}")
        self._load_metrics()
        if not self._metrics:
            logger.info("[MetricService] No metrics loaded, skipping retrieval")
            return []

        try:
            # Compute embeddings
            query_emb = await self._get_embedding(query)
            if query_emb is None:
                logger.warning("[MetricService] Query embedding failed, falling back to keyword match")
                return self._keyword_match(query, top_k)

            # Ensure metric embeddings are computed
            if self._embeddings is None or len(self._embeddings) != len(self._metrics):
                await self._compute_all_embeddings()

            if self._embeddings is None or len(self._embeddings) == 0:
                logger.warning("[MetricService] Metric embeddings empty, falling back to keyword match")
                return self._keyword_match(query, top_k)

            # Compute cosine similarity
            similarities = self._cosine_similarity(query_emb, self._embeddings)

            # Get top-k indices
            top_indices = np.argsort(similarities)[::-1][:top_k]

            # Log top scores for diagnostics
            for i, idx in enumerate(top_indices):
                logger.debug(f"[MetricService] Top {i+1}: {self._metrics[idx].name} (score={similarities[idx]:.3f})")

            results = []
            for idx in top_indices:
                score = similarities[idx]
                if score > 0.3:  # Minimum threshold
                    results.append(self._metrics[idx])
                    logger.info(f"[MetricService] Match: {self._metrics[idx].name} (score={score:.3f})")

            # Resolve dependencies for composite metrics
            results = self._resolve_dependencies(results)

            if not results:
                top_score = similarities[top_indices[0]] if len(top_indices) > 0 else 0
                logger.info(f"[MetricService] No metrics above threshold (top_score={top_score:.3f})")

            return results

        except Exception as e:
            logger.error(f"[MetricService] Embedding retrieval failed: {e}")
            return self._keyword_match(query, top_k)

    def _resolve_dependencies(self, metrics: list[Metric]) -> list[Metric]:
        """解析复合指标的依赖，确保依赖的基础指标也被包含。"""
        result = list(metrics)
        result_names = {m.name for m in result}

        # Find all dependencies from composite metrics
        for m in metrics:
            if m.category == "composite" and m.dependencies:
                for dep_name in m.dependencies:
                    if dep_name not in result_names:
                        # Find the dependency metric
                        for candidate in self._metrics:
                            if candidate.name == dep_name:
                                result.append(candidate)
                                result_names.add(dep_name)
                                break

        return result

    def _keyword_match(self, query: str, top_k: int) -> list[Metric]:
        """关键词匹配（降级方案）。"""
        results = []
        for m in self._metrics:
            if m.name in query or any(dim in query for dim in m.dimensions):
                results.append(m)
                if len(results) >= top_k:
                    break
        return results

    async def _get_embedding(self, text: str) -> list[float] | None:
        """调用 embedding 服务获取文本向量。"""
        try:
            return self._embedding_service.embed_query(text)
        except Exception as e:
            logger.error(f"[MetricService] Embedding request failed: {e}")
        return None

    async def _compute_all_embeddings(self):
        """计算所有指标（名称+描述）的 embedding。"""
        texts = [f"{m.name} {m.description}" for m in self._metrics]
        embeddings = []
        for text in texts:
            emb = await self._get_embedding(text)
            if emb:
                embeddings.append(emb)
            else:
                embeddings.append([0.0] * 1024)  # Fallback zero vector
        self._embeddings = np.array(embeddings)
        logger.info(f"[MetricService] Computed embeddings for {len(embeddings)} metrics")

    @staticmethod
    def _cosine_similarity(query_emb: list[float], metric_embs: np.ndarray) -> np.ndarray:
        """计算查询向量与所有指标向量的余弦相似度。"""
        query_arr = np.array(query_emb)
        # Normalize
        query_norm = np.linalg.norm(query_arr)
        if query_norm == 0:
            return np.zeros(len(metric_embs))
        query_arr = query_arr / query_norm

        # Compute similarity for each metric
        similarities = []
        for emb in metric_embs:
            emb_norm = np.linalg.norm(emb)
            if emb_norm == 0:
                similarities.append(0.0)
            else:
                similarities.append(np.dot(query_arr, emb / emb_norm))
        return np.array(similarities)

    def invalidate_cache(self):
        """清除缓存，强制重新加载。"""
        self._loaded = False
        self._metrics = []
        self._embeddings = None
        logger.info("[MetricService] Cache invalidated")


# Global singleton
_metric_service: MetricService | None = None


def get_metric_service() -> MetricService:
    """获取指标服务单例。"""
    global _metric_service
    if _metric_service is None:
        _metric_service = MetricService()
    return _metric_service

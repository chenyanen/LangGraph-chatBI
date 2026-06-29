"""统一 Embedding 服务：支持 robert-ner、api、ollama 三种模式。"""

from __future__ import annotations

import os
import sys
import time
from typing import Optional

import httpx
from loguru import logger

from config.settings import get_settings, Settings

# Add neo4j-graphrag/src to Python path for Embedder base class
_graphrag_src = os.path.join(os.path.dirname(__file__), '..', 'neo4j-graphrag', 'src')
if _graphrag_src not in sys.path:
    sys.path.insert(0, os.path.abspath(_graphrag_src))

from neo4j_graphrag.embeddings.base import Embedder


class EmbeddingService:
    """统一 Embedding 服务，根据配置切换后端。

    模式说明：
    - robert-ner: 调用 Robert-NER 服务的 /bge/embedding 端点
      请求格式: {"query": ["text1", "text2"]}
      响应格式: [[0.1, 0.2, ...], [0.3, 0.4, ...]]

    - api: 调用标准 Embedding API (OpenAI 兼容格式)
      请求格式: {"input": "text", "model": "bge-m3"}
      响应格式: {"data": [{"embedding": [0.1, 0.2, ...]}]}

    - ollama: 调用本地 Ollama Embedding API
      请求格式: {"model": "bge-m3", "input": "text"}
      响应格式: {"embeddings": [[0.1, 0.2, ...]]}
    """

    def __init__(self, settings: Settings | None = None):
        self._settings = settings or get_settings()
        self._mode = self._settings.embedding_mode
        self._client: httpx.Client | None = None

        if self._mode == "api":
            self._url = self._settings.embedding_base_url.rstrip("/") + "/embeddings"
            self._model = self._settings.embedding_model
            self._api_key = self._settings.embedding_api_key
        elif self._mode == "ollama":
            self._url = self._settings.embedding_base_url.rstrip("/") + "/api/embed"
            self._model = self._settings.embedding_model
            self._api_key = None
        else:  # robert-ner
            self._url = self._settings.robert_ner_service_url.rstrip("/") + "/bge/embedding"
            self._model = None
            self._api_key = None

        logger.info(f"[EmbeddingService] Initialized: mode={self._mode}, url={self._url}")

    @property
    def _http_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=60.0)
        return self._client

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query text."""
        results = self.embed_batch([text])
        return results[0] if results else []

    def embed_batch(self, texts: list[str], max_retries: int = 3, retry_delay: float = 2.0) -> list[list[float]]:
        """Embed multiple texts.

        Args:
            texts: List of texts to embed.
            max_retries: Maximum number of retry attempts.
            retry_delay: Delay between retries in seconds.

        Returns:
            List of embedding vectors, one per input text.
        """
        if not texts:
            return []

        last_error = None
        for attempt in range(max_retries):
            try:
                if self._mode == "api":
                    return self._call_api_mode(texts)
                elif self._mode == "ollama":
                    return self._call_ollama_mode(texts)
                else:  # robert-ner
                    return self._call_robert_ner_mode(texts)
            except Exception as e:
                last_error = e
                if attempt < max_retries - 1:
                    wait = retry_delay * (attempt + 1)
                    logger.warning(f"[EmbeddingService] Attempt {attempt+1} failed: {e}, retrying in {wait}s...")
                    time.sleep(wait)
                else:
                    logger.error(f"[EmbeddingService] Request failed after {max_retries} attempts: {e}")

        raise last_error or RuntimeError("Embedding request failed")

    def _call_api_mode(self, texts: list[str]) -> list[list[float]]:
        """调用标准 Embedding API (OpenAI 兼容格式)。"""
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        embeddings = []
        for text in texts:
            resp = self._http_client.post(
                self._url,
                json={"input": text, "model": self._model},
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()
            embedding = data.get("data", [{}])[0].get("embedding")
            if embedding is None:
                raise ValueError(f"Invalid response format: {data}")
            embeddings.append(embedding)

        return embeddings

    def _call_ollama_mode(self, texts: list[str]) -> list[list[float]]:
        """调用本地 Ollama Embedding API。"""
        headers = {"Content-Type": "application/json"}

        # Ollama 支持批量输入
        resp = self._http_client.post(
            self._url,
            json={"model": self._model, "input": texts},
            headers=headers,
        )
        resp.raise_for_status()
        data = resp.json()

        # 响应格式: {"embeddings": [[0.1, 0.2, ...], [0.3, 0.4, ...]]}
        embeddings = data.get("embeddings")
        if embeddings is None:
            raise ValueError(f"Invalid response format: {data}")

        return embeddings

    def _call_robert_ner_mode(self, texts: list[str]) -> list[list[float]]:
        """调用 Robert-NER 服务的 Embedding 端点。"""
        resp = self._http_client.post(
            self._url,
            json={"query": texts},
        )
        resp.raise_for_status()
        data = resp.json()

        # 响应格式: [[0.1, 0.2, ...], [0.3, 0.4, ...]]
        if not isinstance(data, list):
            raise ValueError(f"Invalid response format: expected list, got {type(data)}")

        return data

    def close(self):
        """Close the HTTP client."""
        if self._client:
            self._client.close()
            self._client = None

    def __del__(self):
        self.close()


class EmbeddingServiceAdapter(Embedder):
    """Adapter to make EmbeddingService compatible with neo4j-graphrag Embedder interface."""

    def __init__(self, embedding_service: EmbeddingService | None = None):
        super().__init__()
        self._service = embedding_service or get_embedding_service()

    def embed_query(self, text: str) -> list[float]:
        """Embed query text."""
        return self._service.embed_query(text)

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple texts."""
        return self._service.embed_batch(texts)

    def close(self):
        """Close the underlying service."""
        self._service.close()


# Global singleton
_embedding_service: EmbeddingService | None = None


def get_embedding_service() -> EmbeddingService:
    """获取 Embedding 服务单例。"""
    global _embedding_service
    if _embedding_service is None:
        _embedding_service = EmbeddingService()
    return _embedding_service

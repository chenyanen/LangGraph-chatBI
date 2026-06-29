from __future__ import annotations

import time
from loguru import logger
from typing import Any, Optional

try:
    import httpx
except ImportError:
    httpx = None  # type: ignore[assignment]

from neo4j_graphrag.embeddings.base import Embedder
from neo4j_graphrag.utils.rate_limit import RateLimitHandler



class HTTPEmbedder(Embedder):
    """Embedder that calls a remote HTTP embedding API (e.g. bge-m3).

    Args:
        url: The embedding API endpoint URL.
        timeout: HTTP request timeout in seconds.
        rate_limit_handler: Optional rate limit handler.
    """

    def __init__(
        self,
        url: str = "http://192.168.0.171:8000/bge/embedding",
        timeout: float = 60.0,
        max_retries: int = 3,
        retry_delay: float = 2.0,
        rate_limit_handler: Optional[RateLimitHandler] = None,
    ) -> None:
        if httpx is None:
            raise ImportError(
                "httpx is required for HTTPEmbedder. "
                "Install it with: pip install httpx"
            )
        super().__init__(rate_limit_handler)
        self.url = url
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self._client = httpx.Client(timeout=timeout)

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query text via HTTP API."""
        results = self.embed_batch([text])
        return results[0]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple texts via HTTP API.

        Args:
            texts: List of texts to embed.

        Returns:
            List of embedding vectors, one per input text.
        """
        if not texts:
            return []

        last_error = None
        for attempt in range(self.max_retries):
            try:
                response = self._client.post(
                    self.url,
                    json={"query": texts},
                )
                response.raise_for_status()
                data = response.json()
                return self._parse_response(data, len(texts))
            except Exception as e:
                last_error = e
                if attempt < self.max_retries - 1:
                    wait = self.retry_delay * (attempt + 1)
                    logger.warning(f"Embedding API attempt {attempt+1} failed: {e}, retrying in {wait}s...")
                    time.sleep(wait)
                else:
                    logger.error(f"Embedding API request failed after {self.max_retries} attempts: {e}")

        raise last_error  # type: ignore[misc]

    def _parse_response(self, data: Any, expected_count: int) -> list[list[float]]:
        """Parse embedding API response into list of vectors.

        Supports common response formats:
        - {"embeddings": [[...], [...]]}
        - {"data": [{"embedding": [...]}, ...]}
        - [[...], [...]]  (direct list of vectors)
        """
        if isinstance(data, dict):
            if "embedding" in data:
                emb = data["embedding"]
                if isinstance(emb, list) and emb and isinstance(emb[0], list):
                    return emb
                return [emb]
            if "embeddings" in data:
                return data["embeddings"]
            if "data" in data:
                return [item["embedding"] for item in data["data"]]
            if "result" in data:
                result = data["result"]
                if isinstance(result, list) and result and isinstance(result[0], list):
                    return result
        if isinstance(data, list) and data and isinstance(data[0], (list, float)):
            return data

        raise ValueError(
            f"Unexpected embedding API response format. "
            f"Expected {expected_count} vectors, got: {str(data)[:200]}"
        )

    def close(self) -> None:
        self._client.close()

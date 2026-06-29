import os
from pathlib import Path
from urllib.parse import quote
from pydantic_settings import BaseSettings
from functools import lru_cache

_PROJECT_ROOT = Path(__file__).parent.parent
_ENV_FILE = _PROJECT_ROOT / ".env"

class Settings(BaseSettings):
    # LLM
    llm_base_url: str = "https://api.example.com/v1"
    llm_model: str = "your-model-name"
    llm_api_key: str = ""
    llm_temperature: float = 0.1
    llm_timeout: float = 600.0

    # Embedding
    embedding_base_url: str = "https://api.example.com/v1"
    embedding_model: str = "bge-m3"
    embedding_api_key: str = ""
    embedding_mode: str = "ollama"  # "robert-ner", "api", or "ollama"

    # MySQL
    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = "123456"
    mysql_database: str = "ice"

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0

    # Robert-NER Service (fine-tuned NER model)
    robert_ner_service_url: str = "http://127.0.0.1:19101"
    robert_ner_entity_source: str = "original_entity"  # "original_entity" or "final_entity"
    entity_extraction_mode: str = "llm"  # "auto", "robert-ner", or "llm"

    # Neo4j Graph Retrieval
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "neo4j123456"
    graph_retrieval_mode: str = "both"  # both/ner/dense
    graph_top_k: int = 8
    graph_reranker_top_k: int = 5

    # Application
    app_host: str = "0.0.0.0"
    app_port: int = 8080
    log_level: str = "INFO"

    # Metric Retrieval
    metric_retrieval_enabled: bool = True

    # SQL Generation Mode: "local" (local template matching), "external" (MixedSearch API)
    sql_generation_mode: str = "local"

    # Example Queries (JSON array string)
    example_queries: str = '[]'

    model_config = {
        "env_file": str(_ENV_FILE) if _ENV_FILE.exists() else None,
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }

    @property
    def db_url(self) -> str:
        pwd = quote(self.mysql_password, safe="")
        return f"mysql+pymysql://{self.mysql_user}:{pwd}@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}?charset=utf8mb4"

    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"


@lru_cache
def get_settings() -> Settings:
    return Settings()

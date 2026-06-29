import json
import re
from pathlib import Path

import httpx
from loguru import logger

from config.settings import get_settings
from src.models.schemas import NEREntity

PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts"


class EntityExtractionService:
    """统一的命名实体抽取服务，支持两种抽取方式（二选一）：

    - "robert-ner": 使用 Robert-NER 微调模型（热启动），支持 original_entity / final_entity 切换
    - "llm": 使用大语言模型 + Prompt（冷启动），无 entity_source 概念
    - "auto": 自动检测 Robert-NER 服务可用性，不可用则降级为 LLM

    通过 settings.entity_extraction_mode 控制使用哪种方式。
    """

    def __init__(self, mode: str | None = None):
        settings = get_settings()
        self.base_url = settings.robert_ner_service_url
        self.default_entity_source = settings.robert_ner_entity_source
        self.timeout = 30.0
        self.mode = mode or getattr(settings, 'entity_extraction_mode', 'auto')
        self._robert_ner_available: bool | None = None

    async def extract_entities(self, query: str, entity_source: str | None = None) -> list[NEREntity]:
        """从用户问题中抽取命名实体。

        根据 self.mode 自动选择抽取方式：
        - "llm": 调用 LLM 抽取，忽略 entity_source 参数
        - "robert-ner": 调用 Robert-NER 服务，使用 entity_source（默认用配置值）
        - "auto": 优先 Robert-NER，不可用则降级 LLM

        Args:
            query: 用户问题文本
            entity_source: Robert-NER 模式下使用 "original_entity" 或 "final_entity"，
                          仅 robert-ner 模式有效，LLM 模式忽略此参数。
        """
        if self.mode == "llm":
            return await self._extract_by_llm(query)
        elif self.mode == "robert-ner":
            return await self._extract_by_robert_ner(query, entity_source)
        else:  # auto
            if await self._is_robert_ner_available():
                return await self._extract_by_robert_ner(query, entity_source)
            else:
                logger.info("[EntityExtraction] Robert-NER unavailable, falling back to LLM")
                return await self._extract_by_llm(query)

    async def _extract_by_robert_ner(self, query: str, entity_source: str | None = None) -> list[NEREntity]:
        """Extract entities using Robert-NER model (hot start)."""
        source = entity_source or self.default_entity_source
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    f"{self.base_url}/predict",
                    json={"query": query, "lower_threshold": 0.9, "link_entity_lower_threshold": 0.9},
                )
                resp.raise_for_status()
                data = resp.json()
                result = data.get("result", {})
                entities = []

                entity_dict = result.get(source, {})
                for entity_data in entity_dict.values():
                    if isinstance(entity_data, dict):
                        entity_data["word"] = str(entity_data["word"])
                        entities.append(NEREntity(**entity_data))
                    elif isinstance(entity_data, list):
                        for e in entity_data:
                            e["word"] = str(e["word"])
                            entities.append(NEREntity(**e))

                return entities
        except Exception as e:
            logger.error(f"NER extraction failed: {e}")
            return []

    async def _extract_by_llm(self, query: str) -> list[NEREntity]:
        """Extract entities using LLM (cold start)."""
        try:
            from src.services.llm_service import get_llm
            from langchain_core.messages import SystemMessage, HumanMessage

            # Load prompts
            system_prompt = self._load_prompt("ner_system.txt")
            user_prompt = self._load_prompt("ner_user.txt").format(query=query)

            if not system_prompt or not user_prompt:
                logger.error("[EntityExtraction] Prompt files not found")
                return []

            # Call LLM
            llm = get_llm(temperature=0.1)
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
            response = await llm.ainvoke(messages)
            text = response.content if hasattr(response, "content") else str(response)
            logger.debug(f"[EntityExtraction] LLM raw response type: {type(text)}, content: {text[:500]}")

            # Ensure text is string
            if not isinstance(text, str):
                text = str(text)

            # Parse response
            entities = self._parse_llm_response(text)
            logger.info(f"[EntityExtraction] LLM extracted {len(entities)} entities")
            return entities

        except Exception as e:
            logger.error(f"LLM extraction failed: {type(e).__name__}: {e}")
            import traceback
            logger.debug(traceback.format_exc())
            return []

    def _parse_llm_response(self, text: str) -> list[NEREntity]:
        """Parse LLM response to extract entities."""
        entities = []
        # logger.debug(f"[EntityExtraction] Raw LLM response: {text[:500]}")

        # Try to extract JSON from response
        json_str = None

        # 1. Try ```json ... ``` code block
        m = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
        if m:
            json_str = m.group(1).strip()
        else:
            # 2. Try ``` ... ``` generic code block
            m = re.search(r'```\s*(\{.*?\})\s*```', text, re.DOTALL)
            if m:
                json_str = m.group(1).strip()
            else:
                # 3. Try to find JSON object (non-greedy for nested objects)
                m = re.search(r'(\{[^{}]*\{[^{}]*\}[^{}]*\}|\{[^{}]*\})', text, re.DOTALL)
                if m:
                    json_str = m.group(1).strip()
                else:
                    # 4. Last resort: try to find any {...} pattern
                    m = re.search(r'(\{.*\})', text, re.DOTALL)
                    if m:
                        json_str = m.group(1).strip()

        if not json_str:
            logger.warning(f"[EntityExtraction] No JSON found in LLM response: {text[:300]}")
            return []

        try:
            data = json.loads(json_str)
            # Handle both {"entities": [...]} and direct list
            if isinstance(data, list):
                entity_list = data
            elif isinstance(data, dict):
                entity_list = data.get("entities", data.get("result", []))
            else:
                logger.warning(f"[EntityExtraction] Unexpected JSON structure: {type(data)}")
                return []

            for item in entity_list:
                if isinstance(item, dict) and "word" in item and "type" in item:
                    entities.append(NEREntity(
                        word=str(item["word"]),
                        type=item["type"],
                        confidence=item.get("confidence", 1.0),
                    ))
        except json.JSONDecodeError as e:
            logger.warning(f"[EntityExtraction] JSON parse error: {e}, json_str={json_str[:200]}")
        except Exception as e:
            logger.warning(f"[EntityExtraction] Parse error: {e}")

        return entities

    async def _is_robert_ner_available(self) -> bool:
        """Check if Robert-NER service is available."""
        if self._robert_ner_available is not None:
            return self._robert_ner_available

        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(f"{self.base_url}/health")
                self._robert_ner_available = resp.status_code == 200
        except Exception:
            self._robert_ner_available = False

        logger.info(f"[EntityExtraction] NER service available: {self._robert_ner_available}")
        return self._robert_ner_available

    def _load_prompt(self, filename: str) -> str:
        """Load prompt template from file."""
        path = PROMPTS_DIR / filename
        if path.exists():
            return path.read_text(encoding="utf-8")
        logger.warning(f"[EntityExtraction] Prompt file not found: {path}")
        return ""

    async def search_sql_match(self, query: str, threshold: float = 0.5) -> list[dict]:
        """Search for matching SQL templates using the NER service."""
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    f"{self.base_url}/matchSql",
                    json={
                        "query": query,
                        "lower_threshold": threshold,
                        "rank_number": 1,
                        "top_n": 10,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                return data.get("search_data", [])
        except Exception as e:
            logger.error(f"SQL match search failed: {e}")
            return []

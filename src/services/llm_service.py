import json
import os
import re
import warnings
warnings.filterwarnings("ignore", message="Parameters.*should be specified explicitly.*model_kwargs")

from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel
from pathlib import Path
from loguru import logger

from config.settings import get_settings

PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts"


def _extract_json_from_text(text: str) -> dict:
    """Extract and parse JSON from LLM output that may contain analysis text before JSON."""
    # Try ```json ... ``` code block first
    m = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
    if m:
        return json.loads(m.group(1))
    # Try ``` ... ``` generic code block
    m = re.search(r'```\s*(\{.*?\})\s*```', text, re.DOTALL)
    if m:
        return json.loads(m.group(1))
    # Try to find last JSON object in the text
    m = re.search(r'(\{[^{}]*\})\s*$', text, re.DOTALL)
    if m:
        return json.loads(m.group(1))
    # Fallback: try parsing the whole text
    return json.loads(text)


def _load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def get_llm(temperature: float | None = None):
    """根据 base_url 自动选择 ChatAnthropic 或 ChatOpenAI。"""
    settings = get_settings()
    base_url = settings.llm_base_url or ""
    api_key = settings.llm_api_key or ""
    model = settings.llm_model
    temp = temperature if temperature is not None else settings.llm_temperature

    # 判断是否使用 Anthropic 格式：
    # 1. 官方 Anthropic API (anthropic.com)
    # 2. 代理路径包含 /anthropic（如 xiaomimimo.com/anthropic）
    use_anthropic = "/anthropic" in base_url.lower()

    if use_anthropic:
        return ChatAnthropic(
            model=model,
            api_key=api_key,
            base_url=base_url,
            temperature=temp,
            max_tokens=10000,
            timeout=settings.llm_timeout,
            model_kwargs={"thinking": {"type": "disabled"}},
            default_headers={"anthropic-version": "2023-06-01"},
        )

    # 否则使用 OpenAI 兼容格式（vLLM、本地 GPU 服务器等）
    return ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url=base_url,
        temperature=temp,
        max_tokens=10000,
        request_timeout=settings.llm_timeout,
    )


def get_llm_node(
    prompt_file: str,
    user_template_file: str,
    response_model: type[BaseModel],
    temperature: float = 0.1,
):
    """Create a LangChain chain: system prompt + user prompt -> structured JSON output."""
    system_text = _load_prompt(prompt_file)
    user_template = _load_prompt(user_template_file)

    prompt = ChatPromptTemplate.from_messages([
        ("system", system_text),
        ("human", user_template),
    ])

    llm = get_llm(temperature=temperature)

    def _parse_response(msg) -> dict:
        text = msg.content if hasattr(msg, "content") else str(msg)
        return _extract_json_from_text(text)

    chain = prompt | llm | RunnableLambda(_parse_response)
    return chain

"""LLM clients: local OpenAI-compatible server (vLLM / llama.cpp) and the cloud audit providers."""

from functools import lru_cache

import anthropic
from openai import OpenAI

from app.config import settings


@lru_cache(maxsize=1)
def local() -> OpenAI:
    return OpenAI(base_url=settings.local_llm_base_url, api_key="local", timeout=120)


@lru_cache(maxsize=1)
def openai_cloud() -> OpenAI:
    return OpenAI(api_key=settings.openai_api_key, timeout=600)


@lru_cache(maxsize=1)
def anthropic_cloud() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=settings.anthropic_api_key, timeout=600)

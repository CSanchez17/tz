"""OpenAI-compatible clients: local server (vLLM / llama.cpp) and the cloud API."""

from functools import lru_cache

from openai import OpenAI

from app.config import settings


@lru_cache(maxsize=1)
def local() -> OpenAI:
    return OpenAI(base_url=settings.local_llm_base_url, api_key="local", timeout=120)


@lru_cache(maxsize=1)
def cloud() -> OpenAI:
    return OpenAI(api_key=settings.openai_api_key, timeout=600)

"""One OpenAI-compatible client for the local server (vLLM / llama.cpp) and the cloud."""

from openai import OpenAI

from app.config import settings

local = OpenAI(base_url=settings.local_llm_base_url, api_key="local")
cloud = OpenAI(api_key=settings.openai_api_key or None) if settings.openai_api_key else None

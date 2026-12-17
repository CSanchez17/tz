"""News triage on the local model. Returns None when disabled, without news, or when the server is unreachable."""

import json
import logging

from app.agents import llm_client
from app.agents.prompts import TRIAGE_SYSTEM
from app.config import settings
from app.schemas.news_triage import NewsTriage

log = logging.getLogger(__name__)


def triage(symbol: str, news: list[dict]) -> NewsTriage | None:
    if not settings.local_llm_enabled or not news:
        return None
    try:
        completion = llm_client.local().chat.completions.parse(
            model=settings.local_llm_model,
            messages=[
                {"role": "system", "content": TRIAGE_SYSTEM},
                {"role": "user", "content": json.dumps({"symbol": symbol, "news": news})},
            ],
            response_format=NewsTriage,
            temperature=0.2,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        return completion.choices[0].message.parsed
    except Exception as e:  # local server down must never stop the pipeline
        log.warning("triage failed for %s: %s", symbol, e)
        return None

"""Двойник OpenAI-совместимого API для демо-режима.

В n8n узел «OpenAI Chat Model» смотрит на Base URL из учётки. В демо это `http://api:8000/v1`:
ответ собирается правилами из services/qualify.py и возвращается тем же JSON, который
просим у настоящей модели. Чтобы включить настоящую нейросеть (OpenAI, DeepSeek, YandexGPT
через совместимый шлюз, локальная модель), достаточно поменять Base URL и ключ в учётке.
"""

import json
import logging
import re
import time
import uuid

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from ..services.qualify import qualify

router = APIRouter(prefix="/v1", tags=["Демо: OpenAI API"])

DEMO_MODEL = "flowhub-demo-rules"

log = logging.getLogger("uvicorn.error")


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(p.get("text", "") for p in content if isinstance(p, dict))
    return ""


def _extract_lead(prompt: str) -> dict:
    """Ищем в промпте JSON заявки. Если его нет — разбираем строки «поле: значение»."""
    for m in re.finditer(r"\{.*\}", prompt, re.S):
        try:
            data = json.loads(m.group(0))
            if isinstance(data, dict):
                return data
        except ValueError:
            continue
    lead = {}
    for line in prompt.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            lead[k.strip().lower()] = v.strip()
    return lead


def answer_for(messages: list[dict]) -> str:
    user = [_text_of(m.get("content")) for m in messages if m.get("role") in ("user", "human")]
    lead = _extract_lead(user[-1] if user else "")
    log.debug("llm-mock: %d сообщений, поля заявки: %s", len(messages), sorted(lead))
    result = qualify(lead)
    result["model"] = "демо-модель на правилах"
    return json.dumps(result, ensure_ascii=False)


@router.get("/models")
async def models():
    return {"object": "list", "data": [
        {"id": DEMO_MODEL, "object": "model", "created": 1764547200, "owned_by": "flowhub"},
        {"id": "gpt-4o-mini", "object": "model", "created": 1764547200, "owned_by": "flowhub-demo"},
    ]}


@router.post("/chat/completions")
async def chat(request: Request):
    body = await request.json()
    content = answer_for(body.get("messages", []))
    model = body.get("model") or DEMO_MODEL
    cid = f"chatcmpl-{uuid.uuid4().hex[:20]}"
    created = int(time.time())
    usage = {"prompt_tokens": 180, "completion_tokens": max(1, len(content) // 3)}
    usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]

    if body.get("stream"):
        def gen():
            first = {"id": cid, "object": "chat.completion.chunk", "created": created, "model": model,
                     "choices": [{"index": 0, "delta": {"role": "assistant", "content": content},
                                  "finish_reason": None}]}
            yield f"data: {json.dumps(first, ensure_ascii=False)}\n\n"
            last = {"id": cid, "object": "chat.completion.chunk", "created": created, "model": model,
                    "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}], "usage": usage}
            yield f"data: {json.dumps(last)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream")

    return {
        "id": cid,
        "object": "chat.completion",
        "created": created,
        "model": model,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop",
                     "logprobs": None}],
        "usage": usage,
    }

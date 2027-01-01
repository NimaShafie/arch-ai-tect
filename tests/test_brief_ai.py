"""The AI brief must survive backends and models that differ in JSON support."""
import asyncio
import json

import httpx

from server.core import config
from server.routers import brief_ai


def _reply(content):
    return {"choices": [{"message": {"content": content}}]}


def _run(monkeypatch, handler):
    monkeypatch.setattr(config, "LLM_API_BASE", "http://llm.test")
    real = httpx.AsyncClient
    monkeypatch.setattr(
        brief_ai.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(handler), **kw),
    )
    return asyncio.run(brief_ai._call_llm("a shop"))


def test_asks_for_the_schema(monkeypatch):
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json=_reply("{}"))

    _run(monkeypatch, handler)
    assert len(seen) == 1
    assert seen[0]["response_format"]["type"] == "json_schema"


def test_retries_without_schema_when_unsupported(monkeypatch):
    seen = []

    def handler(request):
        body = json.loads(request.content)
        seen.append("response_format" in body)
        if seen[-1]:
            return httpx.Response(400, json={"error": "unsupported"})
        return httpx.Response(200, json=_reply('{"project_name": "Shop"}'))

    data = _run(monkeypatch, handler)
    assert seen == [True, False]
    assert brief_ai._extract_brief_from_response(data) == {"project_name": "Shop"}


def test_reads_json_inside_fences_or_prose():
    for text in ('```json\n{"a": 1}\n```', 'Here it is: {"a": 1} Enjoy!'):
        assert brief_ai._extract_brief_from_response(_reply(text)) == {"a": 1}


def test_keeps_invalid_json_as_text():
    brief = brief_ai._extract_brief_from_response(_reply('{"a": }'))
    assert brief["raw_text"] == '{"a": }'

"""Attachments combined with neighbouring features (AC-241, AC-242).

Surface gate (INV-4): src.main:app and src.services.attachments:extract_file
only. The Tavily stub and LLM stub share one pytest HTTPServer, as in
test_websearch_api.py.
"""
import asyncio
import concurrent.futures
import json
import threading
import time

import httpx
from fastapi.testclient import TestClient
from pytest_httpserver import HTTPServer

from src.main import app

DOC = {"name": "plan.txt", "text": "Sky-92"}


def _setup(monkeypatch, httpserver: HTTPServer) -> None:
    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_SYSTEM_PROMPT", "")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "5")
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("TAVILY_ENDPOINT", httpserver.url_for("/search"))
    httpserver.expect_request("/search", method="POST").respond_with_json({
        "query": "q", "follow_up_questions": None, "answer": None, "images": [],
        "results": [{"url": "https://example.org/one", "title": "One",
                     "content": "first fact", "score": 0.9, "raw_content": None}],
        "response_time": 0.5, "request_id": "test",
    })
    httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_data(
        'data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n',
        content_type="text/event-stream",
    )


def _sent(httpserver: HTTPServer) -> list:
    calls = [e for e in httpserver.log if e[0].path == "/v1/chat/completions"]
    assert calls, "LLM endpoint was never called"
    return json.loads(calls[-1][0].data)["messages"]


def test_documents_survive_web_search(monkeypatch, httpserver):
    """AC-241."""
    _setup(monkeypatch, httpserver)
    client = TestClient(app, raise_server_exceptions=False)
    client.post("/api/v1/chat", json={
        "message": "What colour?", "web": True, "documents": [DOC],
    })
    messages = _sent(httpserver)
    final = messages[-1]["content"]
    assert final.count("Sky-92") == 1
    assert "plan.txt" in final and "first fact" in final
    assert final.rstrip().endswith("What colour?")
    assert "Sky-92" not in str(messages[:-1])
    searches = [e for e in httpserver.log if e[0].path == "/search"]
    assert json.loads(searches[-1][0].data)["query"] == "What colour?"


def test_extraction_runs_at_most_four_at_once(monkeypatch):
    """AC-242."""
    import src.services.attachments as attachments

    lock = threading.Lock()
    state = {"now": 0, "peak": 0}

    def slow_extract(name: str, raw: bytes) -> dict:
        with lock:
            state["now"] += 1
            state["peak"] = max(state["peak"], state["now"])
        time.sleep(0.3)
        with lock:
            state["now"] -= 1
        return {"name": name, "size": len(raw), "data": "eA==", "text": "x"}

    monkeypatch.setattr(attachments, "extract_file", slow_extract)

    async def burst() -> list:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await asyncio.gather(*[
                client.post("/api/v1/attachments", params={"name": f"f{i}.txt"}, content=b"x")
                for i in range(8)
            ])

    # A browser test earlier in the same process can leave an event loop
    # running on this thread; run the burst on a thread of its own.
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        responses = pool.submit(asyncio.run, burst()).result()
    assert all(r.status_code == 200 for r in responses)
    assert 1 <= state["peak"] <= 4

import http.client
import json
import os
import socket
import threading
from contextvars import ContextVar
from typing import Iterator, Sequence

import urllib.error
import urllib.request


StreamChunk = tuple[str, ...]

FALLBACK_REPLY = (
    "The language model is currently unavailable. Please try again in a moment."
)
EMPTY_REPLY = "The model gave no answer. Please try again."


class UpstreamCall:
    """Lets another thread cut off one model request, so Stop stops the model.

    The request blocks a worker thread (often for the whole prompt-processing
    phase), so shutting its socket down is the only way to interrupt it.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sock: socket.socket | None = None
        self.cancelled = False

    def attach(self, sock: socket.socket) -> None:
        with self._lock:
            self._sock = sock
            if self.cancelled:
                self._shutdown()

    def cancel(self) -> None:
        with self._lock:
            self.cancelled = True
            self._shutdown()

    def _shutdown(self) -> None:
        if self._sock is None:
            return
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass  # already closed: the request finished first


# Set by the chat route for the request being served; None elsewhere.
current_call: ContextVar[UpstreamCall | None] = ContextVar("current_call", default=None)


class _HTTPConnection(http.client.HTTPConnection):
    def connect(self) -> None:
        super().connect()
        call = current_call.get()
        if call is not None:
            call.attach(self.sock)


class _HTTPSConnection(http.client.HTTPSConnection):
    def connect(self) -> None:
        super().connect()
        call = current_call.get()
        if call is not None:
            call.attach(self.sock)


class _HTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(_HTTPConnection, req)


class _HTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(_HTTPSConnection, req)


# Built once: creating the HTTPS handler loads the system certificates.
_OPENER = urllib.request.build_opener(_HTTPHandler, _HTTPSHandler)


def stream_reply(
    message: str,
    history: Sequence[dict[str, str]] = (),
    endpoint_override: str | None = None,
    model: str | None = None,
    model_identity: str | None = None,
    images: Sequence[tuple[str, str]] = (),
    tools: Sequence[dict] = (),
    followup: Sequence[dict] = (),
) -> Iterator[StreamChunk]:
    endpoint = (
        endpoint_override
        if endpoint_override is not None
        else os.environ.get("LLM_ENDPOINT", "http://localhost:1234/v1/chat/completions")
    )
    try:
        from src.services.settings import get_system_prompt

        LLM_SYSTEM_PROMPT = get_system_prompt()
    except ImportError:
        LLM_SYSTEM_PROMPT = os.environ.get("LLM_SYSTEM_PROMPT", "")
    LLM_TIMEOUT_SECONDS = float(os.environ.get("LLM_TIMEOUT_SECONDS", "120"))

    request_model = model or os.environ.get("LLM_MODEL", "local-model")

    messages: list[dict[str, object]] = []
    if LLM_SYSTEM_PROMPT:
        messages.append({"role": "system", "content": LLM_SYSTEM_PROMPT})
    for entry in history:
        messages.append({"role": entry["role"], "content": entry["content"]})
    if images:
        # M2: the question, then each labelled image, as content parts.
        parts: list[dict[str, object]] = [{"type": "text", "text": message}]
        for label, url in images:
            parts.append({"type": "text", "text": f"[Image: {label}]"})
            parts.append({"type": "image_url", "image_url": {"url": url}})
        messages.append({"role": "user", "content": parts})
    else:
        messages.append({"role": "user", "content": message})

    messages.extend(followup)  # lookups already made for this question

    request_body: dict[str, object] = {
        "model": request_model,
        "messages": messages,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if tools:
        request_body["tools"] = list(tools)
    calls: dict[int, dict] = {}
    context_used: int | None = None

    tokens_yielded = False
    call = current_call.get()
    if call is not None and call.cancelled:
        return

    try:
        headers = {"Content-Type": "application/json"}
        if model_identity is not None:
            headers["X-Vortex-Model-Identity"] = model_identity
        req = urllib.request.Request(
            endpoint,
            json.dumps(request_body).encode(),
            headers,
        )
        with _OPENER.open(req, timeout=LLM_TIMEOUT_SECONDS) as response:
            if response.status != 200:
                yield ("error",)
                return

            buf = b""
            while True:
                chunk = response.read1(4096)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    raw_line, buf = buf.split(b"\n", 1)
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line.startswith("data: "):
                        continue

                    data = line[6:]

                    if data.strip() == "[DONE]":
                        if context_used is not None:
                            yield ("usage", str(context_used))
                        if calls:
                            yield ("tool_calls", json.dumps(list(calls.values())))
                        elif tokens_yielded:
                            yield ("done",)
                        else:
                            yield ("error", EMPTY_REPLY)
                        return

                    try:
                        parsed = json.loads(data)
                        # How much of the model's context this question and its
                        # reply take up. Some servers repeat it; the last counts.
                        usage = parsed.get("usage") or {}
                        asked = usage.get("prompt_tokens")
                        replied = usage.get("completion_tokens")
                        if isinstance(asked, int) and isinstance(replied, int):
                            context_used = asked + replied
                        # A chunk with no choices carries no text — skip it,
                        # don't fail.
                        choices = parsed.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}
                        # A call arrives in pieces: its id and name, then its arguments.
                        for part in delta.get("tool_calls") or []:
                            call_no = part.get("index", 0)
                            whole = calls.setdefault(call_no, {
                                "id": f"call_{call_no}", "type": "function",
                                "function": {"name": "", "arguments": ""},
                            })
                            whole["id"] = part.get("id") or whole["id"]
                            piece = part.get("function") or {}
                            whole["function"]["name"] += piece.get("name") or ""
                            whole["function"]["arguments"] += piece.get("arguments") or ""
                        reasoning = delta.get("reasoning_content")
                        content = delta.get("content")
                        if reasoning:
                            yield ("think", reasoning)
                            tokens_yielded = True
                        if content:
                            yield ("token", content)
                            tokens_yielded = True
                    except (json.JSONDecodeError, KeyError, IndexError):
                        yield ("error",)
                        return

        yield ("error",)

    except urllib.error.HTTPError as exc:
        if model_identity is not None and exc.code in (409, 404):
            yield ("error", "Model unavailable. Reload it or select another model.")
        else:
            yield ("error",)

    except (urllib.error.URLError, http.client.HTTPException, ValueError, OSError):
        yield ("error",)


__all__ = ["stream_reply", "FALLBACK_REPLY", "EMPTY_REPLY", "UpstreamCall", "current_call"]

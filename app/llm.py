"""LLM access with availability failover between Gemini and Groq.

Failover is for availability only (overload, timeouts, short rate-limit waits), never to dodge quota rules:
a provider that says "retry after N seconds" is paused for exactly that long.
"""
import asyncio
import json
import logging
import time

import httpx

from . import config

log = logging.getLogger("ember.llm")


class LLMError(RuntimeError):
    pass


class RetryLater(LLMError):
    def __init__(self, msg: str, wait: float):
        super().__init__(msg)
        self.wait = wait


# purpose -> ordered (provider, model). Chat wants speed and quality; batch labelling wants throughput.
ROUTES = {
    # someone is waiting on chat: Flash-Lite answers in seconds where full Flash can think for a minute
    "chat": [("groq", config.GROQ_MODEL), ("groq", "openai/gpt-oss-20b"),
             ("gemini", config.env("GEMINI_CHAT_MODEL", "gemini-3.5-flash-lite"))],
    "batch": [("groq", config.env("GROQ_BATCH_MODEL", "openai/gpt-oss-20b")), ("groq", config.GROQ_MODEL),
              ("gemini", config.GEMINI_MODEL)],
}
_paused_until: dict[str, float] = {}  # "provider/model" -> unix time it may be tried again
usage_log: list[dict] = []           # recent calls, shown on /api/health


def _retry_after(r: httpx.Response) -> float:
    try:
        return float(r.headers.get("retry-after", "20"))
    except ValueError:
        return 20.0


_http: tuple | None = None  # (event loop, client)


def _client() -> httpx.AsyncClient:
    """One client per event loop: building a new one means a fresh SSL context, which stalls the whole server for
    a few hundred ms, and a fresh TLS handshake per call."""
    global _http
    loop = asyncio.get_running_loop()
    if _http is None or _http[0] is not loop:
        _http = (loop, httpx.AsyncClient())
    return _http[1]


async def _gemini(model, system, messages, json_mode, timeout):
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                     for m in messages],
        "generationConfig": {"temperature": 0.3, **({"responseMimeType": "application/json"} if json_mode else {})},
    }
    r = await _client().post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                             headers={"x-goog-api-key": config.GEMINI_API_KEY}, json=body, timeout=timeout)
    if r.status_code in (429, 503):
        raise RetryLater(f"gemini {model} HTTP {r.status_code}", _retry_after(r) if r.status_code == 429 else 60)
    if r.status_code != 200:
        raise LLMError(f"gemini {model} HTTP {r.status_code}: {r.text[:160]}")
    data = r.json()
    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if not text:
        raise LLMError("gemini returned no text")
    u = data.get("usageMetadata", {})
    return text, {"input": u.get("promptTokenCount", 0), "output": u.get("candidatesTokenCount", 0)}


async def _groq(model, system, messages, json_mode, timeout):
    body = {"model": model, "temperature": 0.3, "messages": [{"role": "system", "content": system}, *messages]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    r = await _client().post("https://api.groq.com/openai/v1/chat/completions",
                             headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"}, json=body, timeout=timeout)
    if r.status_code in (429, 503):
        raise RetryLater(f"groq {model} HTTP {r.status_code}", _retry_after(r))
    if r.status_code != 200:
        raise LLMError(f"groq {model} HTTP {r.status_code}: {r.text[:160]}")
    data = r.json()
    u = data.get("usage", {})
    return data["choices"][0]["message"]["content"], {"input": u.get("prompt_tokens", 0), "output": u.get("completion_tokens", 0)}


CALLS = {"gemini": (_gemini, lambda: config.GEMINI_API_KEY), "groq": (_groq, lambda: config.GROQ_API_KEY)}


async def generate(system: str, messages: list[dict], json_mode: bool = False, timeout: float = 40.0,
                   purpose: str = "chat", max_wait: float = 0) -> dict:
    """Returns {"text", "provider", "model", "usage", "seconds"}. Raises LLMError only if every route failed.

    max_wait: how long the caller accepts sleeping for a rate-limit window before giving up (0 for chat).
    """
    errors = []
    for attempt in range(2):
        shortest_pause = None
        for provider, model in ROUTES[purpose]:
            fn, key = CALLS[provider]
            slot = f"{provider}/{model}"
            if not key():
                continue
            if _paused_until.get(slot, 0) > time.time():
                wait = _paused_until[slot] - time.time()
                shortest_pause = wait if shortest_pause is None else min(shortest_pause, wait)
                continue
            start = time.time()
            try:
                text, usage = await asyncio.wait_for(fn(model, system, messages, json_mode, timeout), timeout + 5)
            except RetryLater as e:
                _paused_until[slot] = time.time() + e.wait
                shortest_pause = e.wait if shortest_pause is None else min(shortest_pause, e.wait)
                errors.append(str(e))
                log.info("%s paused %.0fs", slot, e.wait)
                continue
            except (LLMError, httpx.HTTPError, asyncio.TimeoutError, KeyError, IndexError) as e:
                reason = str(e)[:160] or type(e).__name__
                _paused_until[slot] = time.time() + 60
                errors.append(f"{slot}: {reason}")
                log.warning("%s failed: %s", slot, reason)
                continue
            rec = {"provider": provider, "model": model, "usage": usage,
                   "seconds": round(time.time() - start, 2), "at": time.time()}
            usage_log.append(rec)
            del usage_log[:-50]
            return {"text": text, **rec}
        if attempt == 0 and shortest_pause is not None and shortest_pause <= max_wait:
            await asyncio.sleep(shortest_pause + 0.5)
            continue
        break
    raise LLMError("; ".join(errors[-3:]) or "all LLM providers are paused or unconfigured")


async def generate_json(system: str, prompt: str, timeout: float = 60.0, purpose: str = "batch",
                        max_wait: float = 65) -> tuple[dict, str]:
    if purpose == "chat":  # someone is waiting: a stuck provider should hand over fast, not hold them a minute
        timeout = min(timeout, 20)
    out = await generate(system, [{"role": "user", "content": prompt}], json_mode=True, timeout=timeout,
                         purpose=purpose, max_wait=max_wait)
    text = out["text"].strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try:
        # raw_decode tolerates a model that appends extra text after the first JSON value
        return json.JSONDecoder().raw_decode(text)[0], out["model"]
    except json.JSONDecodeError as e:
        raise LLMError(f"invalid JSON from {out['model']}: {e}") from e

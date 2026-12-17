"""Hindsight is Ember's long-term memory.

What goes in: every answered question with the maintainer's final reply, a lesson about how they edited the draft,
and the project's FAQ. What comes out: recalled facts for each new draft, plus two mental models that Hindsight
keeps up to date: the maintainer's voice and their playbook of recurring fixes.
"""
import asyncio
import logging
from datetime import datetime

from hindsight_client import Hindsight

from . import config

log = logging.getLogger("ember.memory")
_client: Hindsight | None = None

MISSION = (f"You are the memory of an open-source maintainer of {config.PROJECT}. Remember how they answer "
           "community questions: the fixes, workarounds, commands and links they give for each problem, and how "
           "they edit AI-written drafts (tone, length, structure, greetings, phrases they cut or add).")

MODELS = {
    "voice": ("Maintainer voice",
              "How does the maintainer write replies to community questions? Give concrete style rules: tone, "
              "length, structure, greetings and sign-offs, phrases they cut, things they always include."),
    "playbook": ("Fix playbook",
                 f"Which recurring {config.PROJECT} problems has the maintainer answered, and what exact fix, "
                 "command, setting or link did they give for each?"),
}


def client() -> Hindsight:
    global _client
    if _client is None:
        _client = Hindsight(base_url=config.HINDSIGHT_BASE_URL, api_key=config.HINDSIGHT_API_KEY, timeout=90,
                            max_attempts=2)
    return _client


def enabled() -> bool:
    return bool(config.HINDSIGHT_API_KEY)


async def setup() -> None:
    """Creates the bank and the two mental models once; errors mean they already exist."""
    if not enabled():
        return
    try:
        await client().acreate_bank(config.BANK_ID, name="Ember", mission=MISSION)
    except Exception as e:
        log.info("bank: %s", str(e)[:120])
    for mid, (name, query) in MODELS.items():
        try:
            await client().acreate_mental_model(config.BANK_ID, name, query, id=mid, max_tokens=900)
        except Exception as e:
            log.info("mental model %s: %s", mid, str(e)[:120])


async def retain(content: str, *, context: str, document_id: str, tags: list[str],
                 when: datetime | None = None) -> bool:
    if not enabled():
        return False
    try:
        await client().aretain(config.BANK_ID, content, timestamp=when, context=context, document_id=document_id,
                               tags=tags)
        return True
    except Exception as e:
        log.warning("retain failed: %s", str(e)[:200])
        return False


def _fact(r) -> dict:
    return {"id": r.id, "text": r.text, "type": r.type, "context": getattr(r, "context", None),
            "when": str(r.occurred_start or r.mentioned_at or "")[:10] or None, "tags": getattr(r, "tags", None) or []}


async def recall(query: str, max_tokens: int = 1800) -> list[dict]:
    if not enabled():
        return []
    try:
        res = await client().arecall(config.BANK_ID, query, max_tokens=max_tokens, budget="mid",
                                     types=["world", "experience", "observation"])
        return [_fact(r) for r in res.results][:12]
    except Exception as e:
        log.warning("recall failed: %s", str(e)[:200])
        return []


def _get(obj, key, default=None):
    return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)


async def mental_model(mid: str) -> dict:
    """{'content': str, 'updated': str|None}; empty content until Hindsight has refreshed it at least once."""
    if not enabled():
        return {"content": "", "updated": None}
    try:
        m = await client().aget_mental_model(config.BANK_ID, mid, detail="content")
        return {"content": _get(m, "content") or "", "updated": str(_get(m, "last_refreshed_at") or "")[:19] or None}
    except Exception as e:
        log.info("get mental model %s: %s", mid, str(e)[:120])
        return {"content": "", "updated": None}


async def refresh_models() -> None:
    if not enabled():
        return
    await asyncio.gather(*(client().arefresh_mental_model(config.BANK_ID, mid) for mid in MODELS),
                         return_exceptions=True)


async def count() -> int:
    if not enabled():
        return 0
    try:
        res = await client().alist_memories(config.BANK_ID, limit=1)
        return int(_get(res, "total", 0) or 0)
    except Exception as e:
        log.info("count: %s", str(e)[:120])
        return 0


async def recent(limit: int = 30) -> list[dict]:
    if not enabled():
        return []
    try:
        res = await client().alist_memories(config.BANK_ID, limit=limit)
        out = []
        for i in res.items or []:
            d = i if isinstance(i, dict) else i.to_dict()
            out.append({"id": d.get("id"), "text": d.get("text"), "type": d.get("fact_type") or d.get("type"),
                        "context": d.get("context"), "when": str(d.get("mentioned_at") or d.get("date") or "")[:10]})
        return out
    except Exception as e:
        log.info("recent: %s", str(e)[:120])
        return []

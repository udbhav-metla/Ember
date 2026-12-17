"""Hindsight is Ember's long-term memory, one bank per project.

What goes in: every answered question with the maintainer's final reply, a lesson about how they edited the draft,
notes the maintainer teaches, and the project's docs. What comes out: recalled facts for each draft and each public
question, plus two mental models Hindsight keeps up to date: the maintainer's voice and their playbook of fixes.
"""
import asyncio
import logging
from datetime import datetime

from hindsight_client import Hindsight

from . import config

log = logging.getLogger("ember.memory")
_client: Hindsight | None = None
_ready: set[str] = set()  # banks already created this run

# Memories a stranger may be answered from: the maintainer's own words and the project's docs, never style lessons.
PUBLIC_TAGS = ["kind:answer", "kind:faq", "kind:note"]


def mission(name: str) -> str:
    return (f"You are the memory of an open-source maintainer of {name}. Remember how they answer community "
            "questions: the fixes, workarounds, commands and links they give for each problem, and how they edit "
            "AI-written drafts (tone, length, structure, greetings, phrases they cut or add).")


def models(name: str) -> dict[str, tuple[str, str]]:
    return {
        "voice": ("Maintainer voice",
                  "How does the maintainer write replies to community questions? Give concrete style rules: tone, "
                  "length, structure, greetings and sign-offs, phrases they cut, things they always include."),
        "playbook": ("Fix playbook",
                     f"Which recurring {name} problems has the maintainer answered, and what exact fix, "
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


async def setup(bank: str, name: str) -> None:
    """Creates the bank and its two mental models once; errors mean they already exist."""
    if not enabled() or bank in _ready:
        return
    try:
        await client().acreate_bank(bank, name=f"Ember: {name}", mission=mission(name))
    except Exception as e:
        log.info("bank %s: %s", bank, str(e)[:120])
    for mid, (title, query) in models(name).items():
        try:
            await client().acreate_mental_model(bank, title, query, id=mid, max_tokens=900)
        except Exception as e:
            log.info("mental model %s/%s: %s", bank, mid, str(e)[:120])
    _ready.add(bank)


_slots = asyncio.Semaphore(3)


async def retain(bank: str, content: str, *, context: str, document_id: str, tags: list[str],
                 when: datetime | None = None) -> bool:
    if not enabled():
        return False
    async with _slots:  # bulk imports would otherwise trip Hindsight's rate limit
        for attempt in range(4):
            try:
                await client().aretain(bank, content, timestamp=when, context=context, document_id=document_id,
                                       tags=tags)
                return True
            except Exception as e:
                if "429" in str(e)[:40] and attempt < 3:
                    await asyncio.sleep(2 ** attempt * 2)
                    continue
                log.warning("retain failed: %s", str(e)[:120])
                return False
    return False


def _fact(r) -> dict:
    return {"id": r.id, "text": r.text, "type": r.type, "context": getattr(r, "context", None),
            "when": str(r.occurred_start or r.mentioned_at or "")[:10] or None, "tags": getattr(r, "tags", None) or []}


async def recall(bank: str, query: str, max_tokens: int = 1800, tags: list[str] | None = None) -> list[dict]:
    if not enabled():
        return []
    scope = {"tags": tags, "tags_match": "any_strict"} if tags else {}
    try:
        # public recall skips "observation": those are Hindsight's own syntheses and can blend in untrusted text
        types = ["world", "experience"] if tags else ["world", "experience", "observation"]
        res = await client().arecall(bank, query, max_tokens=max_tokens, budget="mid", types=types, **scope)
        return [_fact(r) for r in res.results][:12]
    except Exception as e:
        log.warning("recall failed: %s", str(e)[:200])
        return []


def _get(obj, key, default=None):
    return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)


async def mental_model(bank: str, mid: str) -> dict:
    """{'content': str, 'updated': str|None}; content is empty until Hindsight has something to say."""
    if not enabled():
        return {"content": "", "updated": None}
    try:
        m = await client().aget_mental_model(bank, mid, detail="content")
        content = _get(m, "content") or ""
        if "no information available" in content.lower():
            content = ""
        return {"content": content, "updated": str(_get(m, "last_refreshed_at") or "")[:19] or None}
    except Exception as e:
        log.info("get mental model %s/%s: %s", bank, mid, str(e)[:120])
        return {"content": "", "updated": None}


async def refresh_models(bank: str) -> None:
    if not enabled():
        return
    await asyncio.gather(*(client().arefresh_mental_model(bank, mid) for mid in ("voice", "playbook")),
                         return_exceptions=True)


async def count(bank: str) -> int:
    if not enabled():
        return 0
    try:
        res = await client().alist_memories(bank, limit=1)
        return int(_get(res, "total", 0) or 0)
    except Exception as e:
        log.info("count: %s", str(e)[:120])
        return 0


async def recent(bank: str, limit: int = 30) -> list[dict]:
    if not enabled():
        return []
    try:
        res = await client().alist_memories(bank, limit=limit)
        out = []
        for i in res.items or []:
            d = i if isinstance(i, dict) else i.to_dict()
            out.append({"id": d.get("id"), "text": d.get("text"), "type": d.get("fact_type") or d.get("type"),
                        "context": d.get("context"), "when": str(d.get("mentioned_at") or d.get("date") or "")[:10]})
        return out
    except Exception as e:
        log.info("recent: %s", str(e)[:120])
        return []

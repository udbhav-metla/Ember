"""Ember web app: FastAPI serves the single-page UI from app/static and a small JSON API."""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, config, db, llm, memory

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
STATIC = config.ROOT / "app" / "static"
_tasks: set[asyncio.Task] = set()


def _background(coro) -> None:
    t = asyncio.create_task(coro)
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


@asynccontextmanager
async def lifespan(_app):
    db.init()
    _background(memory.setup())
    if not db.list_items():
        _background(agent.sync())
    yield


app = FastAPI(title="Ember", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
# Only answer to our own host names (blocks DNS rebinding); add a deployed domain via EMBER_HOSTS.
app.add_middleware(TrustedHostMiddleware,
                   allowed_hosts=["localhost", "127.0.0.1", *filter(None, config.env("EMBER_HOSTS").split(","))])


@app.middleware("http")
async def same_origin_writes(request: Request, call_next):
    """Blocks other websites from triggering POSTs here from a visitor's browser (CSRF)."""
    origin = request.headers.get("origin")
    if request.method == "POST" and origin and origin.split("://", 1)[-1] != request.headers.get("host"):
        return JSONResponse({"detail": "Cross-site request refused."}, status_code=403)
    return await call_next(request)


class DraftIn(BaseModel):
    memory: bool = True


class AnswerIn(BaseModel):
    draft: str = Field(max_length=20000)
    final: str = Field(min_length=1, max_length=20000)


class TeachIn(BaseModel):
    text: str = Field(min_length=3, max_length=4000)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/inbox")
def inbox():
    return {"items": db.list_items(), "project": config.PROJECT, "repo": config.REPO}


@app.post("/api/sync")
async def sync():
    return await agent.sync()


@app.get("/api/items/{item_id}")
def item(item_id: str):
    it = db.get_item(item_id)
    if not it:
        raise HTTPException(404, "This question is no longer in the inbox.")
    return {"item": it, "draft": db.latest_draft(item_id, True), "generic": db.latest_draft(item_id, False),
            "reply": db.get_reply(item_id)}


@app.post("/api/items/{item_id}/draft")
async def draft(item_id: str, body: DraftIn):
    try:
        return await agent.draft(item_id, body.memory)
    except KeyError:
        raise HTTPException(404, "This question is no longer in the inbox.")
    except llm.LLMError as e:
        raise HTTPException(503, f"The writing model is busy. Try again in a minute. ({str(e)[:120]})")


@app.post("/api/items/{item_id}/answer")
def answer(item_id: str, body: AnswerIn, tasks: BackgroundTasks):
    if not db.get_item(item_id):
        raise HTTPException(404, "This question is no longer in the inbox.")
    out = agent.answer(item_id, body.draft, body.final)
    tasks.add_task(agent.learn, out["reply_id"], item_id, body.draft, body.final)
    return out


@app.post("/api/items/{item_id}/skip")
def skip(item_id: str):
    db.set_status(item_id, "skipped")
    return {"ok": True}


@app.post("/api/items/{item_id}/restore")
def restore(item_id: str):
    db.set_status(item_id, "new")
    return {"ok": True}


@app.get("/api/memory")
async def memory_state():
    total, voice, playbook, recent = await asyncio.gather(
        memory.count(), memory.mental_model("voice"), memory.mental_model("playbook"), memory.recent(24))
    reps = db.replies()
    return {"enabled": memory.enabled(), "total": total, "voice": voice, "playbook": playbook, "recent": recent,
            "replies": reps, "learning": sum(1 for r in reps if not r["learned"] and r["lesson"] is None)}


@app.post("/api/teach")
async def teach(body: TeachIn):
    if not await agent.teach(body.text.strip()):
        raise HTTPException(503, "Memory is unreachable right now, so the note was not saved. Try again.")
    _background(memory.refresh_models())
    return {"ok": True}


@app.post("/api/import-faq")
async def import_faq():
    n = await agent.import_faq()
    return {"imported": n}


@app.get("/api/health")
def health():
    keys = {"groq": config.GROQ_API_KEY, "gemini": config.GEMINI_API_KEY, "hindsight": config.HINDSIGHT_API_KEY,
            "github": config.GITHUB_TOKEN, "youtube": config.YOUTUBE_API_KEY, "exa": config.EXA_API_KEY}
    return {"configured": {k: bool(v) for k, v in keys.items()}, "recent_llm_calls": llm.usage_log[-5:]}

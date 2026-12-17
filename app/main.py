"""Ember web app: FastAPI serves the maintainer UI, the public Ask page and a small JSON API."""
import asyncio
import logging
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, config, db, llm, memory, sources

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
STATIC = config.ROOT / "app" / "static"
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
_tasks: set[asyncio.Task] = set()


def _background(coro) -> None:
    t = asyncio.create_task(coro)
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


@asynccontextmanager
async def lifespan(_app):
    db.init()
    for p in db.projects():
        _background(memory.setup(p["bank"], p["name"]))
        if not db.list_items(p["repo"]):
            _background(agent.sync(p))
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


def project(repo: str | None) -> dict:
    p = db.get_project(repo or config.REPO)
    if not p:
        raise HTTPException(404, "Ember isn't set up for that project yet.")
    return p


class DraftIn(BaseModel):
    memory: bool = True


class AnswerIn(BaseModel):
    draft: str = Field(max_length=20000)
    final: str = Field(min_length=1, max_length=20000)


class TeachIn(BaseModel):
    text: str = Field(min_length=3, max_length=4000)


class ProjectIn(BaseModel):
    repo: str = Field(min_length=3, max_length=201)


class AskIn(BaseModel):
    project: str = Field(min_length=3, max_length=201)
    question: str = Field(min_length=8, max_length=2000)
    escalate: bool = False


# ---------- pages ----------
@app.get("/")
def landing():
    return FileResponse(STATIC / "landing.html")


@app.get("/app")
def maintainer_app():
    return FileResponse(STATIC / "index.html")


@app.get("/ask/{owner}/{name}")
def ask_page(owner: str, name: str):
    project(f"{owner}/{name}")
    return FileResponse(STATIC / "ask.html")


# ---------- projects ----------
@app.get("/api/projects")
def list_projects():
    return {"projects": db.projects(), "default": config.REPO}


@app.post("/api/projects")
async def add_project(body: ProjectIn):
    repo = body.repo.strip().removeprefix("https://github.com/").strip("/")
    if not REPO_RE.match(repo) or any(part.strip(".") == "" for part in repo.split("/")):
        raise HTTPException(422, "Use the owner/name form, like fastapi/fastapi.")
    if existing := db.get_project(repo):
        return existing
    info = await sources.repo_info(repo)
    if not info:
        raise HTTPException(404, f"No public GitHub repo called {repo}.")
    full = info["full_name"]
    bank = "EMBER-" + re.sub(r"[^A-Za-z0-9]+", "-", full).upper()
    p = db.add_project(full, info["name"], bank)
    _background(memory.setup(p["bank"], p["name"]))
    _background(agent.sync(p))
    return p


# ---------- maintainer inbox ----------
@app.get("/api/inbox")
def inbox(project_repo: str | None = None):
    p = project(project_repo)
    return {"items": db.list_items(p["repo"]), "project": p["name"], "repo": p["repo"]}


@app.post("/api/sync")
async def sync(project_repo: str | None = None):
    return await agent.sync(project(project_repo))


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
async def memory_state(project_repo: str | None = None):
    p = project(project_repo)
    total, voice, playbook, recent = await asyncio.gather(
        memory.count(p["bank"]), memory.mental_model(p["bank"], "voice"),
        memory.mental_model(p["bank"], "playbook"), memory.recent(p["bank"], 24))
    reps = db.replies(p["repo"])
    return {"enabled": memory.enabled(), "total": total, "voice": voice, "playbook": playbook, "recent": recent,
            "replies": reps, "learning": sum(1 for r in reps if not r["learned"] and r["lesson"] is None)}


@app.post("/api/teach")
async def teach(body: TeachIn, project_repo: str | None = None):
    p = project(project_repo)
    if not await agent.teach(p, body.text.strip()):
        raise HTTPException(503, "Memory is unreachable right now, so the note was not saved. Try again.")
    _background(memory.refresh_models(p["bank"]))
    return {"ok": True}


@app.post("/api/import-docs")
async def import_docs(project_repo: str | None = None):
    return {"imported": await agent.import_docs(project(project_repo))}


# ---------- public Ask page ----------
_asks: dict[str, deque] = defaultdict(deque)
ASK_LIMIT, ASK_WINDOW = 8, 600  # questions per visitor per 10 minutes


def _rate_limited(ip: str) -> bool:
    # shortcut: in-memory per-process limit; move to a shared store if Ember runs on several servers
    q, now = _asks[ip], time.time()
    while q and now - q[0] > ASK_WINDOW:
        q.popleft()
    if len(q) >= ASK_LIMIT:
        return True
    q.append(now)
    return False


@app.get("/api/public/{owner}/{name}")
def public(owner: str, name: str):
    p = project(f"{owner}/{name}")
    return {"name": p["name"], "repo": p["repo"], "answered": db.public_answers(p["repo"])}


@app.post("/api/ask")
async def ask(body: AskIn, request: Request):
    p = project(body.project)
    if _rate_limited(request.client.host if request.client else "?"):
        raise HTTPException(429, "That's a lot of questions at once. Try again in a few minutes.")
    try:
        return await agent.ask(p, body.question, body.escalate)
    except llm.LLMError:
        raise HTTPException(503, "Answers are busy right now. Try again in a minute.")


@app.get("/api/health")
def health():
    keys = {"groq": config.GROQ_API_KEY, "gemini": config.GEMINI_API_KEY, "hindsight": config.HINDSIGHT_API_KEY,
            "github": config.GITHUB_TOKEN, "youtube": config.YOUTUBE_API_KEY, "exa": config.EXA_API_KEY}
    return {"configured": {k: bool(v) for k, v in keys.items()}, "recent_llm_calls": llm.usage_log[-5:]}

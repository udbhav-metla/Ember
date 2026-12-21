"""Ember web app: FastAPI serves the maintainer UI, the public Ask page and a small JSON API."""
import asyncio
import hashlib
import hmac
import ipaddress
import logging
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import json

from . import agent, band, clusters, config, db, llm, memory, sources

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
        if not db.list_items(p["repo"]) and not config.env("VERCEL"):  # every cold start would re-sync
            _background(agent.sync(p))
    for r in db.unlearned():  # learning survives a restart
        _background(agent.learn(r["id"], r["item_id"], r["draft_text"], r["final_text"]))
    yield


app = FastAPI(title="Ember", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
# Only answer to our own host names (blocks DNS rebinding); add a deployed domain via EMBER_HOSTS.
app.add_middleware(TrustedHostMiddleware,
                   allowed_hosts=["localhost", "127.0.0.1", *config.HOSTS])


@app.middleware("http")
async def same_origin_writes(request: Request, call_next):
    """Blocks other websites from triggering POSTs here from a visitor's browser (CSRF)."""
    origin = request.headers.get("origin")
    if request.method == "POST" and origin and origin.split("://", 1)[-1] != request.headers.get("host"):
        return JSONResponse({"detail": "Cross-site request refused."}, status_code=403)
    return await call_next(request)


# ---------- maintainer access ----------
MAINTAINER_PREFIXES = ("/api/inbox", "/api/sync", "/api/items", "/api/memory", "/api/teach", "/api/import-docs",
                       "/api/health", "/api/clusters", "/api/band", "/api/report")
COOKIE = "ember_admin"
LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def _token(key: str) -> str:
    return hashlib.sha256(f"ember-admin:{key}".encode()).hexdigest()  # the cookie never holds the key itself


def _is_maintainer(request: Request) -> bool:
    if config.ADMIN_KEY:
        return hmac.compare_digest(request.cookies.get(COOKIE, ""), _token(config.ADMIN_KEY))
    if config.HOSTS:
        return False  # deployed without a key: behind a proxy every visitor can look local, so lock it
    return bool(request.client) and request.client.host in LOOPBACK  # no key: this machine only


def _maintainer_only(request: Request) -> bool:
    path = request.url.path
    return (path == "/app" or path.startswith(MAINTAINER_PREFIXES)
            or (path == "/api/projects" and request.method == "POST"))


@app.middleware("http")
async def maintainer_gate(request: Request, call_next):
    if _maintainer_only(request) and not _is_maintainer(request):
        if request.url.path == "/app":
            return RedirectResponse("/login", status_code=303)
        return JSONResponse({"detail": "Maintainer sign-in required."}, status_code=401)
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


class LoginIn(BaseModel):
    key: str = Field(min_length=1, max_length=500)


_logins: dict[str, deque] = defaultdict(deque)


# ---------- pages ----------
@app.get("/login")
def login_page():
    return FileResponse(STATIC / "login.html")


@app.post("/api/login")
def login(body: LoginIn, request: Request):
    if not config.ADMIN_KEY:
        raise HTTPException(400, "No maintainer key is set on this server. Set EMBER_ADMIN_KEY, or open it on this machine.")
    if len(config.ADMIN_KEY) < 16:
        raise HTTPException(500, "EMBER_ADMIN_KEY is too short to be safe. Use 16 or more random characters.")
    # the right key always works, so nobody can lock the maintainer out; wrong guesses are slowed per network
    # (the key is far too long to guess, so this only stops noisy scripts)
    if not hmac.compare_digest(body.key, config.ADMIN_KEY):
        net = _network(_visitor_ip(request))
        if _over(_logins[net], 10, 600) or _over(_logins["*site*"], 100, 600):
            raise HTTPException(429, "Too many wrong tries. Wait ten minutes.")
        _logins[net].append(time.time())
        _logins["*site*"].append(time.time())
        raise HTTPException(401, "That key doesn't match.")
    res = JSONResponse({"ok": True})
    res.set_cookie(COOKIE, _token(config.ADMIN_KEY), httponly=True, samesite="strict",
                   secure=request.url.scheme == "https", max_age=60 * 60 * 24 * 14)
    return res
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
    bank = f"EMBER-GH{int(info['id'])}"  # GitHub's numeric id: one bank per repo, no name collisions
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


@app.get("/api/clusters")
def get_clusters(project_repo: str | None = None):
    return {"clusters": clusters.group(db.items_full(project(project_repo)["repo"]))}


def _digest(p: dict) -> str:
    items = db.items_full(p["repo"])
    return band.digest(p["repo"], [i for i in items if i["status"] == "new"], clusters.group(items),
                       [i for i in items if i["status"] == "new" and i["source"] == "ask"])


@app.get("/api/band")
async def band_state(project_repo: str | None = None):
    st = await band.status()
    return {**st, "rooms": await band.rooms() if not st["ready"] else [], "preview": _digest(project(project_repo))}


@app.post("/api/band/digest")
async def band_digest(project_repo: str | None = None):
    out = await band.post(_digest(project(project_repo)))
    if not out["posted"]:
        raise HTTPException(503, f"Couldn't post to Band: {out['reason']}")
    return out


@app.get("/api/report")
def report(project_repo: str | None = None):
    """The learning report: the scripted demo run (if any) beside this maintainer's real answers."""
    p = project(project_repo)
    run = config.ROOT / "data" / f"learning-{p['repo'].replace('/', '__')}.json"
    return {"demo": json.loads(run.read_text(encoding="utf-8")) if run.exists() else None,
            "replies": db.replies(p["repo"])}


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


def _status(item_id: str, status: str) -> None:
    if not db.get_item(item_id):
        raise HTTPException(404, "This question is no longer in the inbox.")
    db.set_status(item_id, status)


@app.post("/api/items/{item_id}/skip")
def skip(item_id: str):
    _status(item_id, "skipped")
    return {"ok": True}


@app.post("/api/items/{item_id}/restore")
def restore(item_id: str):
    _status(item_id, "new")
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
ASK_LIMIT, ASK_WINDOW = 8, 600  # questions per visitor network per 10 minutes
MODEL_BUDGET = 200              # public questions per 10 minutes that may use the models, for everyone together
INBOX_BUDGET = 60               # new public questions per 10 minutes that may land in the inbox
# shortcut: in-memory per-process limits; move to a shared store if Ember runs on several servers


def _over(q: deque, cap: int, window: float) -> bool:
    now = time.time()
    while q and now - q[0] > window:
        q.popleft()
    return len(q) >= cap


def _network(ip: str) -> str:
    """Visitors are counted by network (/24 for IPv4, /64 for IPv6): new addresses from one network don't help."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    return str(ipaddress.ip_network(f"{addr}/{24 if addr.version == 4 else 64}", strict=False))


def _rate_limited(ip: str) -> bool:
    q = _asks[_network(ip)]
    if _over(q, ASK_LIMIT, ASK_WINDOW):
        return True
    q.append(time.time())
    return False


def _inbox_budget_left() -> bool:
    """A site-wide cap on new questions reaching the inbox, so a flood from many networks can't bury real ones.
    Instant answers don't count against it."""
    q = _asks["*inbox*"]
    if _over(q, INBOX_BUDGET, ASK_WINDOW):
        return False
    q.append(time.time())
    return True


def _model_budget_left() -> bool:
    """Bounds what strangers can spend on the models. When it runs out, questions still reach the maintainers;
    they just skip the instant answer, so no one is locked out."""
    q = _asks["*models*"]
    if _over(q, MODEL_BUDGET, ASK_WINDOW):
        return False
    q.append(time.time())
    return True


def _visitor_ip(request: Request) -> str:
    # Render's public services sit behind Cloudflare, which overwrites CF-Connecting-IP with the real visitor
    # on every request; X-Forwarded-For is passed through unfiltered, so a visitor could forge it.
    if config.env("RENDER") and request.headers.get("cf-connecting-ip"):
        try:
            return str(ipaddress.ip_address(request.headers["cf-connecting-ip"].strip()))
        except ValueError:
            pass  # not an address: fall back, and the site-wide limits still apply
    # Vercel sets X-Real-IP itself and replaces any value a visitor sends
    if config.env("VERCEL") and request.headers.get("x-real-ip"):
        try:
            return str(ipaddress.ip_address(request.headers["x-real-ip"].strip()))
        except ValueError:
            pass
    return request.client.host if request.client else "?"


@app.get("/api/public/{owner}/{name}")
def public(owner: str, name: str):
    p = project(f"{owner}/{name}")
    return {"name": p["name"], "repo": p["repo"], "answered": db.public_answers(p["repo"])}


@app.post("/api/ask")
async def ask(body: AskIn, request: Request):
    if len(re.findall(r"[^\W\d_]", body.question)) < 6:  # emoji, digits or symbols only: nothing to answer
        raise HTTPException(422, "Write the question in words, so the maintainers can answer it.")
    p = project(body.project)
    if _rate_limited(_visitor_ip(request)):
        raise HTTPException(429, "That's a lot of questions at once. Try again in a few minutes.")
    try:
        out = await agent.ask(p, body.question, body.escalate or not _model_budget_left(), _inbox_budget_left)
        if out.get("busy"):
            raise HTTPException(429, "The maintainers' inbox is taking a lot of questions right now. "
                                     "Try again in a few minutes.")
        if out.get("new") and band.enabled():  # tell the team where they already work
            _background(band.notify_queued(p["repo"]))
        return out
    except llm.LLMError:
        raise HTTPException(503, "Answers are busy right now. Try again in a minute.")


@app.get("/api/health")
def health():
    keys = {"groq": config.GROQ_API_KEY, "gemini": config.GEMINI_API_KEY, "hindsight": config.HINDSIGHT_API_KEY,
            "github": config.GITHUB_TOKEN, "youtube": config.YOUTUBE_API_KEY, "exa": config.EXA_API_KEY}
    return {"configured": {k: bool(v) for k, v in keys.items()}, "recent_llm_calls": llm.usage_log[-5:]}

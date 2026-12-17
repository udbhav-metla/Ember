"""Community questions from three public places. Each adapter returns normalized items and skips what it can't read.

Reddit blocks automated readers (HTTP 403), so forum threads come through Exa's web search instead.
"""
import asyncio
import hashlib
import html
import logging
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import httpx

from . import config

log = logging.getLogger("ember.sources")
TIMEOUT = httpx.Timeout(30.0)


def _clean(text: str, limit: int) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    return re.sub(r"[ \t]+", " ", re.sub(r"\n{3,}", "\n\n", text)).strip()[:limit]


def _item(source: str, url: str, title: str, body: str, author: str | None, created_at: str, **meta) -> dict:
    return {
        "id": f"{source}:{hashlib.sha1(url.encode()).hexdigest()[:12]}",
        "source": source, "url": url, "title": _clean(title, 200), "body": _clean(body, 2500),
        "author": author or "unknown", "created_at": created_at, "meta": meta,
    }


async def github_issues(c: httpx.AsyncClient, repo: str, limit: int = 30) -> list[dict]:
    r = await c.get(f"https://api.github.com/repos/{repo}/issues", headers=_gh_headers(),
                    params={"state": "open", "sort": "created", "direction": "desc", "per_page": 60})
    r.raise_for_status()
    out = []
    for i in r.json():
        if "pull_request" in i:  # the issues endpoint also returns PRs
            continue
        out.append(_item("github", i["html_url"], i["title"], i.get("body") or "", i["user"]["login"], i["created_at"],
                         labels=[l["name"] for l in i.get("labels", [])], comments=i.get("comments", 0),
                         number=i["number"]))
    return out[:limit]


async def youtube_questions(c: httpx.AsyncClient, name: str, videos: int = 6, per_video: int = 3) -> list[dict]:
    if not config.YOUTUBE_API_KEY:
        return []
    since = (datetime.now(timezone.utc) - timedelta(days=120)).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = await c.get("https://www.googleapis.com/youtube/v3/search", params={
        "part": "snippet", "q": f"{name} tutorial", "type": "video", "order": "viewCount",
        "publishedAfter": since, "maxResults": videos}, headers={"x-goog-api-key": config.YOUTUBE_API_KEY})
    r.raise_for_status()
    out = []
    for v in r.json().get("items", []):
        vid, vtitle = v["id"]["videoId"], html.unescape(v["snippet"]["title"])
        cr = await c.get("https://www.googleapis.com/youtube/v3/commentThreads", params={
            "part": "snippet", "videoId": vid, "order": "relevance", "maxResults": 50,
            "textFormat": "plainText"}, headers={"x-goog-api-key": config.YOUTUBE_API_KEY})
        if cr.status_code != 200:  # comments disabled on this video
            continue
        kept = 0
        for t in cr.json().get("items", []):
            s = t["snippet"]["topLevelComment"]["snippet"]
            text = s.get("textOriginal") or s.get("textDisplay") or ""
            # questions only: a question mark and enough words to answer
            if "?" not in text or len(text) < 60 or t["snippet"].get("totalReplyCount", 0) > 2:
                continue
            sentences = re.split(r"(?<=[?.!])\s+", text.strip())
            first = next((x for x in sentences if x.endswith("?") and len(x) > 25), None)
            if not first:
                continue
            url = f"https://www.youtube.com/watch?v={vid}&lc={t['id']}"
            out.append(_item("youtube", url, first[:140], text, s.get("authorDisplayName", "").lstrip("@"),
                             s["publishedAt"], video=vtitle, likes=s.get("likeCount", 0)))
            kept += 1
            if kept >= per_video:
                break
    return out


_ENGLISH = {"the", "and", "to", "is", "i", "a", "of", "it", "my", "with", "for", "in", "on", "you", "this", "that"}


async def forum_threads(c: httpx.AsyncClient, name: str, limit: int = 8) -> list[dict]:
    if not config.EXA_API_KEY:
        return []
    since = (datetime.now(timezone.utc) - timedelta(days=60)).strftime("%Y-%m-%dT00:00:00.000Z")
    r = await c.post("https://api.exa.ai/search", headers={"x-api-key": config.EXA_API_KEY}, json={
        "query": f"forum thread where someone asks for help with {name}",
        "numResults": limit * 3, "startPublishedDate": since, "type": "auto",
        "excludeDomains": ["github.com", "youtube.com"],
        "contents": {"text": {"maxCharacters": 1800}}})
    r.raise_for_status()
    out = []
    for x in r.json().get("results", []):
        text = x.get("text") or ""
        title = x.get("title") or ""
        if name.lower() not in (text + title).lower():
            continue
        if sum(ch.isascii() for ch in title + text[:300]) < 0.95 * len(title + text[:300]):
            continue  # shortcut: English threads only; drafts are written in English
        words = re.findall(r"[a-z']+", (title + " " + text[:600]).lower())
        if sum(w in _ENGLISH for w in words) < 0.15 * max(len(words), 1):
            continue
        host = urlparse(x["url"]).netloc.removeprefix("www.")
        out.append(_item("forum", x["url"], x.get("title") or host, text, x.get("author") or host,
                         x.get("publishedDate") or datetime.now(timezone.utc).isoformat(), site=host))
    return out[:limit]


async def collect(repo: str, name: str) -> tuple[list[dict], dict]:
    """Returns (items, per-source report). One failing source never blocks the others."""
    report = {}
    async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True) as c:
        jobs = {"github": github_issues(c, repo), "youtube": youtube_questions(c, name), "forum": forum_threads(c, name)}
        results = await asyncio.gather(*jobs.values(), return_exceptions=True)
    items = []
    for name, res in zip(jobs, results):
        if isinstance(res, BaseException):
            # never echo exception text: it can contain request URLs
            reason = f"HTTP {res.response.status_code}" if isinstance(res, httpx.HTTPStatusError) else type(res).__name__
            log.warning("%s failed: %s", name, reason)
            report[name] = {"ok": False, "error": reason}
        else:
            items += res
            report[name] = {"ok": True, "count": len(res)}
    return items, report


def _gh_headers() -> dict:
    h = {"Accept": "application/vnd.github+json"}
    if config.GITHUB_TOKEN:
        h["Authorization"] = f"Bearer {config.GITHUB_TOKEN}"
    return h


async def repo_info(repo: str) -> dict | None:
    """The public GitHub repo, or None if it doesn't exist."""
    async with httpx.AsyncClient(timeout=TIMEOUT) as c:
        r = await c.get(f"https://api.github.com/repos/{repo}", headers=_gh_headers())
    return r.json() if r.status_code == 200 else None


async def project_docs(repo: str) -> list[tuple[str, str]]:
    """The project's FAQ (or, failing that, its README) split into (heading, text) sections to seed Ember's memory."""
    async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True) as c:
        for path in ("docs/faq.mdx", "docs/faq.md", "FAQ.md", "README.md"):
            r = await c.get(f"https://raw.githubusercontent.com/{repo}/HEAD/{path}")
            if r.status_code == 200:
                break
        else:
            return []
    parts = re.split(r"^##\s+", r.text, flags=re.M)[1:]
    out = []
    for p in parts:
        head, _, body = p.partition("\n")
        body = body.strip()
        if body:
            out.append((head.strip(), body[:2500]))
    return out

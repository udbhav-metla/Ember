"""SQLite holds the inbox and reply history. Hindsight holds what Ember has learned from them."""
import json
import sqlite3
import time
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
  id TEXT PRIMARY KEY, source TEXT, url TEXT, title TEXT, body TEXT, author TEXT,
  created_at TEXT, fetched_at REAL, status TEXT DEFAULT 'new', meta TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS drafts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, item_id TEXT, text TEXT, memory_on INTEGER,
  recalled TEXT, note TEXT, model TEXT, created_at REAL
);
CREATE TABLE IF NOT EXISTS projects (
  repo TEXT PRIMARY KEY, name TEXT, bank TEXT, added_at REAL
);
CREATE TABLE IF NOT EXISTS replies (
  id INTEGER PRIMARY KEY AUTOINCREMENT, item_id TEXT, draft_text TEXT, final_text TEXT,
  edit_ratio REAL, lesson TEXT, learned INTEGER DEFAULT 0, sent_at REAL
);
"""


@contextmanager
def conn():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(config.DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init() -> None:
    with conn() as c:
        c.executescript(SCHEMA)
        if "checks" not in {r["name"] for r in c.execute("PRAGMA table_info(drafts)")}:
            c.execute("ALTER TABLE drafts ADD COLUMN checks TEXT DEFAULT '[]'")
        if "project" not in {r["name"] for r in c.execute("PRAGMA table_info(items)")}:
            c.execute("ALTER TABLE items ADD COLUMN project TEXT")  # databases from before multi-project
        c.execute("UPDATE items SET project=? WHERE project IS NULL", (config.REPO,))
        c.execute("INSERT OR IGNORE INTO projects (repo, name, bank, added_at) VALUES (?,?,?,?)",
                  (config.REPO, config.PROJECT, config.BANK_ID, time.time()))


def projects() -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT repo, name, bank FROM projects ORDER BY added_at")]


def get_project(repo: str) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT repo, name, bank FROM projects WHERE lower(repo)=lower(?)", (repo,)).fetchone()
    return dict(r) if r else None


def add_project(repo: str, name: str, bank: str) -> dict:
    with conn() as c:
        c.execute("INSERT OR IGNORE INTO projects (repo, name, bank, added_at) VALUES (?,?,?,?)",
                  (repo, name, bank, time.time()))
    return get_project(repo)


def _row(r) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    for k in ("meta", "recalled", "checks"):
        if k in d and isinstance(d[k], str):
            d[k] = json.loads(d[k] or "null")
    return d


def upsert_items(project: str, items: list[dict]) -> int:
    """Adds new items; never resets the status of items already answered or skipped."""
    added = 0
    with conn() as c:
        for it in items:
            cur = c.execute(
                "INSERT OR IGNORE INTO items (id, project, source, url, title, body, author, created_at, fetched_at, meta)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (it["id"], project, it["source"], it["url"], it["title"], it["body"], it["author"], it["created_at"],
                 time.time(), json.dumps(it.get("meta", {}))))
            added += cur.rowcount
    return added


def list_items(project: str) -> list[dict]:
    with conn() as c:
        rows = c.execute("SELECT id, source, url, title, substr(body,1,240) AS body, author, created_at, status, meta"
                         " FROM items WHERE project=? ORDER BY created_at DESC", (project,)).fetchall()
    return [_row(r) for r in rows]


def get_item(item_id: str) -> dict | None:
    with conn() as c:
        return _row(c.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone())


def set_status(item_id: str, status: str) -> None:
    with conn() as c:
        c.execute("UPDATE items SET status=? WHERE id=?", (status, item_id))


def add_draft(item_id: str, text: str, memory_on: bool, recalled: list, note: str, model: str,
              checks: list | None = None) -> dict:
    with conn() as c:
        cur = c.execute("INSERT INTO drafts (item_id, text, memory_on, recalled, note, model, created_at, checks)"
                        " VALUES (?,?,?,?,?,?,?,?)",
                        (item_id, text, int(memory_on), json.dumps(recalled), note, model, time.time(),
                         json.dumps(checks or [])))
        return _row(c.execute("SELECT * FROM drafts WHERE id=?", (cur.lastrowid,)).fetchone())


def latest_draft(item_id: str, memory_on: bool = True) -> dict | None:
    with conn() as c:
        return _row(c.execute("SELECT * FROM drafts WHERE item_id=? AND memory_on=? ORDER BY id DESC LIMIT 1",
                              (item_id, int(memory_on))).fetchone())


def add_reply(item_id: str, draft_text: str, final_text: str, edit_ratio: float) -> int:
    with conn() as c:
        cur = c.execute("INSERT INTO replies (item_id, draft_text, final_text, edit_ratio, sent_at) VALUES (?,?,?,?,?)",
                        (item_id, draft_text, final_text, edit_ratio, time.time()))
        c.execute("UPDATE items SET status='answered' WHERE id=?", (item_id,))
        return cur.lastrowid


def finish_reply(reply_id: int, lesson: str, learned: bool) -> None:
    with conn() as c:
        c.execute("UPDATE replies SET lesson=?, learned=? WHERE id=?", (lesson, int(learned), reply_id))


def get_reply(item_id: str) -> dict | None:
    with conn() as c:
        return _row(c.execute("SELECT * FROM replies WHERE item_id=? ORDER BY id DESC LIMIT 1", (item_id,)).fetchone())


def replies(project: str) -> list[dict]:
    with conn() as c:
        rows = c.execute("SELECT r.id, r.item_id, r.edit_ratio, r.lesson, r.learned, r.sent_at, i.title, i.source"
                         " FROM replies r JOIN items i ON i.id = r.item_id WHERE i.project=? ORDER BY r.id",
                         (project,)).fetchall()
    return [_row(r) for r in rows]


def public_answers(project: str, limit: int = 20) -> list[dict]:
    """What the maintainer chose to send, newest first: the public page's answered list."""
    with conn() as c:
        rows = c.execute("SELECT i.id, i.title, i.source, i.url, r.final_text, r.sent_at FROM replies r"
                         " JOIN items i ON i.id = r.item_id WHERE i.project=?"
                         " AND r.id IN (SELECT max(id) FROM replies GROUP BY item_id)"
                         " ORDER BY r.sent_at DESC LIMIT ?", (project, limit)).fetchall()
    return [dict(r) for r in rows]


def unlearned() -> list[dict]:
    """Answers whose lesson never got written (the server stopped mid-learn); retried at startup."""
    with conn() as c:
        rows = c.execute("SELECT id, item_id, draft_text, final_text FROM replies WHERE lesson IS NULL").fetchall()
    return [dict(r) for r in rows]


def items_full(project: str) -> list[dict]:
    with conn() as c:
        rows = c.execute("SELECT id, title, substr(body,1,600) AS body, status, source FROM items WHERE project=?",
                         (project,)).fetchall()
    return [dict(r) for r in rows]


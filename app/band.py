"""Band AI desktop: Ember reports to the maintainer team's Band room.

Ember posts a short digest (new questions, repeat clusters, public questions waiting) into one Band room through the
`band` CLI, as the signed-in Band user. It only posts what the maintainer asked it to: on Refresh, when a public
question is queued, or when they press "Send to Band". Nothing is posted outside Band.
"""
import asyncio
import logging
import shutil

from . import config

log = logging.getLogger("ember.band")
ROOM = config.env("EMBER_BAND_ROOM")          # Band chat id, from `band room list`
MENTION = config.env("EMBER_BAND_MENTION")    # participant id to notify; Band requires one unless mentionless is on


def enabled() -> bool:
    return bool(ROOM and shutil.which("band"))


async def _band(*args: str, timeout: float = 20) -> tuple[int, str]:
    proc = await asyncio.create_subprocess_exec("band", *args, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return 1, "timed out"
    return proc.returncode or 0, out.decode("utf-8", "replace")


async def status() -> dict:
    if not shutil.which("band"):
        return {"ready": False, "reason": "Band desktop isn't installed on this server"}
    if not ROOM:
        return {"ready": False, "reason": "Set EMBER_BAND_ROOM to a room id from `band room list`"}
    code, out = await _band("room", "participants", ROOM)
    return {"ready": code == 0, "room": ROOM, "reason": "" if code == 0 else out.strip()[:200]}


def digest(project: str, open_items: list[dict], clusters: list[dict], waiting: list[dict]) -> str:
    """The message body: plain text, short, every line a fact from the inbox."""
    lines = [f"Ember digest for {project}", f"{len(open_items)} open questions"]
    if clusters:
        lines.append("Asked more than once:")
        lines += [f"- {c['label']} ({len(c['items'])} people)" for c in clusters[:5]]
    if waiting:
        lines.append("Waiting from the public Ask page:")
        lines += [f"- {w['title'][:120]}" for w in waiting[:5]]
    return "\n".join(lines)


async def post(text: str) -> dict:
    if not enabled():
        return {"posted": False, "reason": "Band room not configured"}
    args = ["room", "send", ROOM, text]
    if MENTION:
        args += ["--mention", MENTION]
    code, out = await _band(*args)
    if code != 0:
        log.warning("band send failed: %s", out[:200])
        return {"posted": False, "reason": out.strip()[:200]}
    return {"posted": True}


def parse_rooms(text: str) -> list[dict]:
    """`band room list` prints `<id>  <name>` lines."""
    rooms = []
    for line in text.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2 and len(parts[0]) >= 32:
            rooms.append({"id": parts[0], "name": parts[1]})
    return rooms


async def rooms() -> list[dict]:
    if not shutil.which("band"):
        return []
    code, out = await _band("room", "list")
    return parse_rooms(out) if code == 0 else []


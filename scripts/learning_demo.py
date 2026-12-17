"""Proves the memory works: a scripted maintainer answers N real questions and we measure how much each draft needed.

The maintainer here is a fixed set of habits (no greetings, no sign-offs, no headings, under 90 words). Each round:
draft with memory, draft without memory, apply the habits to both, record how much each changed, then answer and let
Ember learn. If memory works, the memory line falls while the no-memory line stays flat.

Run on a fresh memory so earlier tests don't help it:
    $env:EMBER_DB="data/demo.db"; $env:EMBER_BANK_ID="EMBER-DEMO-1"; .venv\\Scripts\\python scripts\\learning_demo.py
Writes data/learning-<owner>__<repo>.json, which the app's memory report shows.
"""
import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import agent, config, db, memory  # noqa: E402

GREETING = re.compile(r"^(hi|hello|hey|thanks|thank you|great question|good question)\b", re.I)
CLOSING = re.compile(r"^(let me know|hope this helps|feel free|happy to help|cheers|best|good luck|if you)", re.I)


def maintainer_edit(text: str, limit: int = 90) -> str:
    """The scripted maintainer's habits, applied the same way every time."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    paras = [p for p in paras if not GREETING.match(p) and not CLOSING.match(p)]
    paras = [re.sub(r"^#{1,6}\s+.*$", "", p, flags=re.M).strip() for p in paras]  # no headings
    paras = [re.sub(r"\*\*([^*]+)\*\*:?\s*", r"\1: ", p) for p in paras if p]      # no bold labels
    out, words = [], 0
    for p in paras:
        n = len(p.split())
        if words + n > limit and out:
            break
        out.append(p)
        words += n
    return "\n\n".join(out)


async def wait_for_refresh(bank: str, before: str | None, timeout: float = 60) -> None:
    end = time.time() + timeout
    while time.time() < end:
        if (await memory.mental_model(bank, "voice"))["updated"] != before:
            return
        await asyncio.sleep(4)


async def main(n: int) -> None:
    db.init()
    p = db.get_project(config.REPO)
    await memory.setup(p["bank"], p["name"])
    if not db.list_items(p["repo"]):
        print("fetching questions...")
        await agent.sync(p)
    print("importing docs...", await agent.import_docs(p))
    questions = [i for i in db.list_items(p["repo"]) if i["status"] == "new" and i["source"] == "github"][:n]
    rounds = []
    for k, q in enumerate(questions, 1):
        with_mem = await agent.draft(q["id"], True)
        without = await agent.draft(q["id"], False)
        final = maintainer_edit(with_mem["text"])
        r_mem = agent.edit_ratio(with_mem["text"], final)
        r_gen = agent.edit_ratio(without["text"], maintainer_edit(without["text"]))
        before = (await memory.mental_model(p["bank"], "voice"))["updated"]
        out = agent.answer(q["id"], with_mem["text"], final)
        await agent.learn(out["reply_id"], q["id"], with_mem["text"], final)
        await wait_for_refresh(p["bank"], before)
        rounds.append({"round": k, "title": q["title"], "with_memory": r_mem, "without_memory": r_gen})
        print(f"{k:>2}  with memory {r_mem:5.0%}   without {r_gen:5.0%}   {q['title'][:60]}")
    path = config.ROOT / "data" / f"learning-{p['repo'].replace('/', '__')}.json"
    path.write_text(json.dumps({"repo": p["repo"], "ran_at": time.time(), "editor": "no greetings, no sign-offs, "
                                "no headings, under 90 words", "rounds": rounds}, indent=2), encoding="utf-8")
    print("wrote", path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=10)
    asyncio.run(main(ap.parse_args().n))

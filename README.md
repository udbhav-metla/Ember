# Ember

**The maintainer inbox that learns your voice.**

Open-source maintainers answer the same questions again and again, scattered across GitHub issues, YouTube comments and forum threads. Ember collects them into one inbox, drafts each reply from what you've answered before, and learns from every edit you make. The first draft sounds like a generic chatbot. After a handful of answers it writes like you and cites the fix you gave three weeks ago.

This build answers for [ollama/ollama](https://github.com/ollama/ollama), using live public data.

## How it works

1. **Collect.** Ember pulls open GitHub issues, question-style YouTube comments on recent Ollama videos, and forum threads found through Exa search.
2. **Recall.** For each question, Ember asks Hindsight for related memories: past answers, documented fixes, and notes you've taught it.
3. **Draft.** The writing model gets those memories plus two Hindsight *mental models*, **Maintainer voice** and **Fix playbook**, and writes the reply in first person. It's told never to invent commands, flags or links.
4. **Edit and answer.** You fix anything that doesn't sound like you. A live meter shows how much of the draft you changed. Ember never posts anything itself; you copy the reply into the original thread.
5. **Learn.** When you mark a question answered, Ember works out what your edit says about your style ("keep replies short, lead with the command"), saves both the answer and that lesson to Hindsight, and refreshes the two mental models.

The **learning curve** in the right panel plots how much you changed each draft. As Ember learns, the line falls.

## How Hindsight memory is used

| Hindsight feature | What Ember uses it for |
|---|---|
| `retain` | Saves every answered question with your final reply (`kind:answer`), the editing lesson (`kind:style`), notes you teach it (`kind:note`) and the project FAQ (`kind:faq`). |
| `recall` | Before each draft, finds the memories that match the new question. The UI lists which ones were recalled and which the draft actually used. |
| Mental models | `voice` holds your writing rules, learned from your edits. `playbook` holds recurring problems and the fixes you give. Both refresh after each answer and appear in the memory panel. |
| Bank mission | Tells Hindsight what to pay attention to: fixes, commands and links, and how the maintainer edits AI drafts. |

**Compare without memory** writes the same reply with memory switched off, side by side, so you can see what memory adds.

The 3D scene behind the interface is the memory itself: every bright point is one memory in the Hindsight bank. Points light up and connect to the core when Ember recalls them, and new points flare when it learns.

## Run it

You need Python 3.11+.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env   # then fill in your keys
.venv\Scripts\python -m uvicorn app.main:app --port 8765
```

Open http://localhost:8765. On first start Ember fetches questions automatically. Click **Teach Ember**, then **Import the project FAQ**, to give it a head start.

### Keys

| Key | Used for | Required |
|---|---|---|
| `HINDSIGHT_API_KEY` | Long-term memory ([Hindsight](https://hindsight.vectorize.io/)) | Yes |
| `GROQ_API_KEY` | Writing drafts (`openai/gpt-oss-120b`, falling back to `qwen/qwen3-32b`) | Yes |
| `GEMINI_API_KEY` | Backup writing model when Groq is busy | No |
| `GITHUB_TOKEN` | Reading issues (works without it, at a lower rate limit) | No |
| `YOUTUBE_API_KEY` | Reading YouTube comments | No |
| `EXA_API_KEY` | Finding forum threads | No |

Ember reads the first `.env` it finds in its folder or any parent folder. Never commit `.env`.

To answer for a different project, set `EMBER_REPO` (for example `fastapi/fastapi`) and `EMBER_PROJECT`.

### Keyboard

`J` / `K` move through the inbox, `D` drafts a reply, `Ctrl+Enter` marks it answered.

## Project layout

```
app/
  main.py      FastAPI routes and static files
  agent.py     drafting with recall, learning from edits
  memory.py    Hindsight bank, recall, retain, mental models
  sources.py   GitHub, YouTube and forum adapters
  llm.py       Groq / Gemini with failover
  db.py        SQLite inbox and reply history
  static/      glass UI (index.html, app.css, app.js) and the three.js memory scene (scene.js)
tests/
```

## Limits

- Reddit blocks automated readers, so forum threads come from Exa web search instead.
- Forum results are filtered to English with a simple word check.
- Ember drafts only. It never posts to GitHub, YouTube or forums.

## Tests

```powershell
.venv\Scripts\python -m pytest -q
```

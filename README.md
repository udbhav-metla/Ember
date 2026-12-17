# Ember

**The maintainer inbox that learns your voice.**

Open-source maintainers answer the same questions again and again, scattered across GitHub issues, YouTube comments and forum threads. Ember collects them into one inbox, drafts each reply from what you've answered before, and learns from every edit you make. The first draft sounds like a generic chatbot. After a handful of answers it writes like you and cites the fix you gave three weeks ago.

It works for any public GitHub project (it starts with [ollama/ollama](https://github.com/ollama/ollama)), using live public data, and each project gets its own memory.

Then it goes one step further: a **public Ask page** per project answers people directly from replies the maintainer already approved. When memory has no clear answer, the question goes to the maintainer's inbox instead of a guess. One maintainer's answers end up helping everyone who asks after them.

## Three pages

| Page | Who it's for |
|---|---|
| `/` | Everyone. A hand-drawn 3D walkthrough of the problem and how Ember solves it, plus a box to try a question. |
| `/app` | Maintainers. The inbox: pick a question, draft, edit, mark it answered. Switch or add projects from the top bar. |
| `/ask/<owner>/<repo>` | People with a question. Answers from approved replies, with the past replies it used, and a button to send it to the maintainers anyway. |

## How it works

1. **Collect.** For the chosen project, Ember pulls open GitHub issues, question-style YouTube comments on recent videos about it, and forum threads found through Exa search.
2. **Recall.** For each question, Ember asks Hindsight for related memories: past answers, documented fixes, and notes you've taught it.
3. **Draft.** The writing model gets those memories plus two Hindsight *mental models*, **Maintainer voice** and **Fix playbook**, and writes the reply in first person. It's told never to invent commands, flags or links.
4. **Edit and answer.** You fix anything that doesn't sound like you. A live meter shows how much of the draft you changed. Ember never posts anything itself; you copy the reply into the original thread.
5. **Learn.** When you mark a question answered, Ember works out what your edit says about your style ("keep replies short, lead with the command"), saves both the answer and that lesson to Hindsight, and refreshes the two mental models.

The **learning curve** in the memory drawer plots how much you changed each draft. As Ember learns, the line falls.

## How Hindsight memory is used

| Hindsight feature | What Ember uses it for |
|---|---|
| Banks | One bank per project (`EMBER` for Ollama, `EMBER-OWNER-REPO` for projects you add), so projects never mix. |
| `retain` | Saves every answered question with your final reply (`kind:answer`), the editing lesson (`kind:style`), notes you teach it (`kind:note`) and the project's FAQ or README (`kind:faq`). |
| `recall` | Before each draft, finds the memories that match the new question. The UI lists which ones were recalled and which the draft actually used. |
| Tag-scoped `recall` | The public Ask page recalls only `kind:answer`, `kind:faq` and `kind:note`, so strangers are answered from what the maintainer approved, never from private style lessons. |
| Mental models | `voice` holds your writing rules, learned from your edits. `playbook` holds recurring problems and the fixes you give. Both refresh after each answer and appear in the memory panel. |
| Bank mission | Tells Hindsight what to pay attention to: fixes, commands and links, and how the maintainer edits AI drafts. |

**Compare without memory** writes the same reply with memory switched off, side by side, so you can see what memory adds.

## The look

Everything is drawn in white ink on a blueprint, and only what memory touches glows ember orange. The home page's 3D walkthrough is three.js line art that "boils" like hand animation (each stroke is drawn twice and re-jittered eight times a second); scrolling moves the camera through five chapters, from one desk buried in repeated questions to the public asking the ember directly. Icons are from [Streamline Freehand](https://www.streamlinehq.com/icons/streamline-freehand) (free set, credited in the footer). Type is Architects Daughter and Recursive.

## Run it

You need Python 3.11+.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env   # then fill in your keys
.venv\Scripts\python -m uvicorn app.main:app --port 8765
```

Open http://localhost:8765 for the walkthrough, or http://localhost:8765/app for the inbox. On first start Ember fetches questions automatically. In the inbox, press **Import docs** in the guide to give it a head start. To add a project, open the project menu next to the name and choose **Add a project**.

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
  static/      landing (walkthrough in landing.js), inbox (index.html, app.js), public Ask page (ask.*),
               shared tokens in site/, drawn icons in icons.js
tests/
```

## Limits

- Reddit blocks automated readers, so forum threads come from Exa web search instead.
- Forum results are filtered to English with a simple word check.
- Ember drafts only. It never posts to GitHub, YouTube or forums.
- The inbox and every write API are for the maintainer: with `EMBER_ADMIN_KEY` unset they answer only on this machine; set it before deploying and sign in at `/login`. The home page and Ask pages stay public.
- The public Ask page recalls only the maintainer's own answers, docs and notes. The community question that prompted an answer is stored separately and never shown to the public.
- The public Ask page is limited to 8 questions per visitor every 10 minutes, counted in memory on one server.
- Ask-page answers are AI-written from approved replies; the footer tells readers to check commands before running them.

## Tests

```powershell
.venv\Scripts\python -m pytest -q
```

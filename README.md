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

The **learning curve** in the memory drawer plots how much you changed each draft. As Ember learns, the line falls. **Open the memory report** puts it beside a scripted run (below) that measures memory against no memory on the same questions.

### Asked more than once

Ember groups open questions that ask the same thing (word overlap, no model call). The inbox marks them "Asked 3 times". Answer one, and Ember opens the next one in the group already drafted, with your answer to its twin at the top of the draft's memories.

### Every command and link is checked

Each draft lists every command and link in it and whether your past answers, docs or the question itself contain it. Anything not found is underlined in red, so a made-up flag or URL is caught before you send. The public Ask page goes further: if an answer contains a command or link the maintainers never gave, it isn't shown, and the question goes to the inbox instead.

### Band

Ember posts to your team's Band room through the Band desktop CLI (`band room send`): a digest of open questions and repeats when you press **Band** in the top bar, and a short note (at most one every 10 minutes) when the public Ask page sends questions to the inbox. Visitors' words never go to Band; it gets counts only, and repeat groups are labelled by their shortest title with links and mentions stripped. Set `EMBER_BAND_ROOM` to a room id from `band room list` (and `EMBER_BAND_MENTION` to a participant id if your room needs a mention). Without it, the Band dialog shows the digest and your rooms so you can pick one.

### Proving it learns

```powershell
$env:EMBER_DB="data/demo.db"; $env:EMBER_BANK_ID="EMBER-DEMO-1"; .venv\Scripts\python -u scripts\learning_demo.py -n 10
```

A scripted maintainer with fixed habits (no greetings or sign-offs, no headings, under 90 words) answers 10 real issues. Each round drafts with memory and without, measures how much each needed changing, then answers and lets Ember learn. Use a fresh bank id each run so earlier runs don't help. The result appears in the memory report.

## How Hindsight memory is used

| Hindsight feature | What Ember uses it for |
|---|---|
| Banks | One bank per project (`EMBER` for Ollama, `EMBER-GH<GitHub repo id>` for projects you add), so projects never mix. |
| `retain` | Saves your final reply (`kind:answer`), the question that prompted it (`kind:question`, private), the editing lesson (`kind:style`), notes you teach it (`kind:note`) and the project's FAQ or README (`kind:faq`). Saves retry on rate limits, and answers whose learning was cut off by a restart are learned again at startup. |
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
  clusters.py  groups questions that ask the same thing
  band.py      Band desktop digest and notifications
  llm.py       Groq / Gemini with failover
  db.py        SQLite inbox and reply history
  static/      landing (walkthrough in landing.js), inbox (index.html, app.js), public Ask page (ask.*),
               shared tokens in site/, drawn icons in icons.js, memory report (report.js), Band dialog (band-ui.js)
scripts/learning_demo.py   measures memory against no memory
tests/                     run in CI on every push (.github/workflows/test.yml)
Dockerfile
```

## Limits

- Reddit blocks automated readers, so forum threads come from Exa web search instead.
- Forum results are filtered to English with a simple word check.
- Ember drafts only. It never posts to GitHub, YouTube or forums.
- The inbox and every write API are for the maintainer: with `EMBER_ADMIN_KEY` unset they answer only on this machine; set it before deploying and sign in at `/login`. The home page and Ask pages stay public.
- The public Ask page recalls only the maintainer's own answers, docs and notes. The community question that prompted an answer is stored separately and never shown to the public.
- The public Ask page is limited to 8 questions per visitor every 10 minutes, counted in memory on one server.
- Ask-page answers are AI-written from approved replies; the footer tells readers to check commands before running them.

## Deploy

```powershell
docker build -t ember .
docker run -p 8765:8765 --env-file ..\.env -e EMBER_ADMIN_KEY=<long random key> -e EMBER_HOSTS=ember.example.com -v ember-data:/srv/data ember
```

With `EMBER_HOSTS` set and no `EMBER_ADMIN_KEY`, the inbox stays locked for everyone, because behind a proxy every visitor can look local. The Band digest needs the Band desktop app, so it works where Ember runs next to it, not inside the container.

## Tests

```powershell
.venv\Scripts\python -m pytest -q
```

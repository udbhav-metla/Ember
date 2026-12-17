<div align="center">

<img src="docs/media/walkthrough.webp" alt="Ember's hand-drawn 3D walkthrough: a maintainer at a desk buried in questions, an ember that collects every answer, and the public asking it directly" width="100%">

# Ember

### Answer each question once.

**A maintainer inbox with a memory.** Ember remembers how you answered, drafts the next reply in your voice,<br>and lets the public ask your past answers directly, so the next person isn't kept waiting.

[See it](#see-it) · [How memory is used](#how-hindsight-memory-is-used) · [Run it](#run-it) · [Proof it learns](#proof-it-learns)

</div>

<br>

> One maintainer. Thousands of people asking.
> Most of the questions were answered last month, in a thread nobody will find.
> So the maintainer writes the same reply again, from scratch, and someone else waits.

Ember is built for that desk. It gathers questions from **GitHub issues, YouTube comments and forum threads** into one inbox. Every reply you send becomes memory in [Hindsight](https://hindsight.vectorize.io/). The next draft recalls it, and Ember learns your style from how you edit. Then a public **Ask page** answers newcomers from the replies you already approved, and sends anything it can't answer to you.

It works on any public GitHub project with live data. Each project gets its own memory.

<br>

## See it

<table>
<tr>
<td width="50%" valign="top">

**The inbox.** Pick a question, press Draft. Ember recalls your past answers and writes in your voice. Every command and link in the draft is checked against your memory, and anything you never said is marked before you send.

</td>
<td width="50%" valign="top">

**The public Ask page.** A visitor asks, and Ember answers only from replies the maintainers approved, showing which ones it used. Unsure? It doesn't guess. The question goes to the inbox.

</td>
</tr>
<tr>
<td><img src="docs/media/inbox.webp" alt="Drafting a reply in the inbox, the command check under it, then the memory report"></td>
<td><img src="docs/media/ask.webp" alt="A visitor asks how to reach Ollama from other machines and gets an answer built from three past replies"></td>
</tr>
</table>

<br>

## What makes it different

| | |
|---|---|
| **It learns your voice** | Mark a reply answered and Ember works out what your edit says about you ("lead with the command, skip the greeting"). Two learned profiles, *voice* and *fix playbook*, shape every draft after that. |
| **Answer once, resolve the repeats** | Questions that ask the same thing are grouped ("Asked 3 times"). Answer one and Ember opens the next, drafted from the answer you just gave. |
| **It can't invent a fix** | Each command and link in a draft is checked against your past answers and docs. A link that appears only in the asker's own message is labelled as such, never as verified. The public page refuses to show an answer with a command nobody approved. |
| **Strangers never steer it** | Community text is fenced as untrusted, kept out of public memory, and never relayed to your team's channel. |
| **It meets your team where they are** | A digest of open questions and repeats goes to your [Band](#band) room in one click. |
| **It never posts for you** | Ember drafts. You send. |

<br>

## Proof it learns

`scripts/learning_demo.py` runs a scripted maintainer through 10 real Ollama issues. Every question is drafted twice, with memory and without, and both drafts get the same edits (no greetings or sign-offs, no headings, under 90 words). Then Ember learns from the answer.

| Share of the draft that had to change | First 3 answers | Last 3 answers |
|---|---:|---:|
| **With Ember's memory** | **1%** | **0%** |
| Same questions, no memory | 69% | 84% |

The memory report in the app plots both lines. Use a fresh bank id for each run so earlier runs don't help:

```powershell
$env:EMBER_DB="data/demo.db"; $env:EMBER_BANK_ID="EMBER-DEMO-2"; .venv\Scripts\python -u scripts\learning_demo.py -n 10
```

<br>

## How it works

```
 GitHub issues ─┐
 YouTube        ├─▶ inbox ─▶ recall ─▶ draft in your voice ─▶ you edit and send ─▶ learn
 forum threads ─┘               ▲                                                   │
                                └──────────────── Hindsight memory ◀────────────────┘
                                                        │
                            public Ask page ◀── approved answers only
```

1. **Collect.** Open GitHub issues, question-style YouTube comments on recent videos, and forum threads found through Exa search.
2. **Recall.** For each question, Hindsight returns related memories: past answers, documented fixes, notes you taught it. A repeat brings its answered twin to the top.
3. **Draft.** The writing model gets those memories plus the *voice* and *playbook* mental models. It's told never to invent commands, flags or links, and the check makes sure.
4. **Edit and send.** A live meter shows how much of the draft you changed. You copy the reply into the original thread.
5. **Learn.** Ember saves your answer and the lesson from your edit, then refreshes both mental models.

<br>

## How Hindsight memory is used

| Hindsight feature | What Ember does with it |
|---|---|
| **Banks** | One bank per project (`EMBER` for Ollama, `EMBER-GH<GitHub repo id>` for projects you add), so projects never mix. |
| **`retain`** | Saves your final reply (`kind:answer`), the question that prompted it (`kind:question`, private), the editing lesson (`kind:style`), notes you teach it (`kind:note`) and the project's FAQ or README (`kind:faq`). Saves retry on rate limits, and answers cut off by a restart are learned again at startup. |
| **`recall`** | Before each draft, finds memories that match the new question. The inbox shows which were recalled and which the draft actually used. |
| **Tag-scoped `recall`** | The public page recalls only `kind:answer`, `kind:faq` and `kind:note`: strangers are answered from what the maintainer approved, never from style lessons or other people's questions. |
| **Mental models** | `voice` holds your writing rules, learned from edits. `playbook` holds recurring problems and their fixes. Both refresh after each answer and show in the memory panel. |
| **Bank mission** | Tells Hindsight what matters here: fixes, commands, links, and how this maintainer edits AI drafts. |

**Compare without memory** writes the same reply with memory off, side by side, so you can see what memory adds on any question.

<br>

## Band

Ember posts to your team's Band room through the Band desktop CLI (`band room send`): a digest of open questions and repeats when you press **Band** in the top bar, and a short notice (at most one every 10 minutes) when the public page sends questions to the inbox. Visitors' words never go to Band, only counts. Issue titles in the digest have links and mentions stripped.

Set `EMBER_BAND_ROOM` to a room id from `band room list`, and `EMBER_BAND_MENTION` to a participant id if your room needs a mention. Until then, the Band dialog shows the digest and your rooms so you can pick one.

<br>

## The look

White ink on a blueprint. Only what memory touches glows ember orange.

The walkthrough at the top is three.js line art that *boils* like hand animation: every stroke is drawn twice and re-jittered eight times a second. Scrolling moves the camera through five chapters, from one desk buried in repeated questions to the public asking the ember directly. Borders are wobbled with an SVG turbulence filter so the whole interface looks drawn, while text stays crisp.

Type is Architects Daughter and Recursive. Icons are from [Streamline Freehand](https://www.streamlinehq.com/icons/streamline-freehand) (free set, credited in the footer).

<br>

## Run it

Python 3.11+.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env   # then fill in your keys
.venv\Scripts\python -m uvicorn app.main:app --port 8765
```

| Page | For |
|---|---|
| http://localhost:8765 | Everyone: the walkthrough, and a box to try a question |
| http://localhost:8765/app | Maintainers: the inbox. Press **Import docs** for a head start, or add any project from the project menu |
| http://localhost:8765/ask/ollama/ollama | People with a question |

**Keyboard:** `J` / `K` move through the inbox, `D` drafts, `Ctrl+Enter` marks answered.

### Keys

| Key | Used for | Required |
|---|---|---|
| `HINDSIGHT_API_KEY` | Long-term memory | Yes |
| `GROQ_API_KEY` | Writing drafts (`openai/gpt-oss-120b`, falling back to `openai/gpt-oss-20b`, then Gemini Flash-Lite) | Yes |
| `GEMINI_API_KEY` | Backup writing model when Groq is busy | No |
| `GITHUB_TOKEN` | Reading issues (works without it, at a lower rate limit) | No |
| `YOUTUBE_API_KEY` | Reading YouTube comments | No |
| `EXA_API_KEY` | Finding forum threads | No |
| `EMBER_ADMIN_KEY` | Maintainer sign-in once deployed | When deployed |
| `EMBER_BAND_ROOM` | Band room for the digest | No |

Ember reads the first `.env` in its folder or any parent folder. Never commit `.env`.

### Deploy

```powershell
docker build -t ember .
docker run -p 8765:8765 --env-file .env -e EMBER_ADMIN_KEY=<long random key> -e EMBER_HOSTS=ember.example.com -v ember-data:/srv/data ember
```

The inbox and every write action need the maintainer key; sign in at `/login`. With `EMBER_HOSTS` set and no key, the inbox stays locked for everyone, because behind a proxy every visitor can look local. The home page and Ask pages stay public. The Band digest needs the Band desktop app next to Ember, so it doesn't work inside the container.

<br>

## Under the hood

```
app/
  main.py       routes, maintainer sign-in, rate limits
  agent.py      drafting with recall, learning from edits, the command check, the public answer
  memory.py     Hindsight banks, recall, retain, mental models
  sources.py    GitHub, YouTube and forum adapters
  clusters.py   groups questions that ask the same thing
  band.py       Band digest and notices
  llm.py        Groq / Gemini with failover
  db.py         SQLite inbox and reply history
  static/       walkthrough (landing.js), inbox (app.js), Ask page (ask.*), memory report, drawn icons
scripts/
  learning_demo.py   measures memory against no memory
  record_clips.py    records the clips in this README
tests/               run on every push
```

```powershell
.venv\Scripts\python -m pytest -q
```

### Limits

- Reddit blocks automated readers, so forum threads come from Exa web search.
- Repeat detection uses word overlap: it misses paraphrases that share no words.
- The public page allows 8 questions per visitor every 10 minutes, counted on one server.
- Public answers are AI-written from approved replies; the page tells readers to check commands before running them.

<br>

<div align="center">

Made with white ink, an ember, and [Hindsight](https://hindsight.vectorize.io/) memory.

</div>

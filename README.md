# Onboarding Metro

*Built for the AI Builders Challenge – North America (sponsored by IBM SkillsBuild), AI for Business track.*

**Upload your company's onboarding guides. Get a step-by-step route of what a new hire needs to do, in order, and help following it.**

![The route Granite proposed from five sample guides, with the "What the AI did" card](docs/screenshots/admin-review.png)

A new hire gets a handbook, an IT setup guide, a security policy, a benefits sheet and a team directory, then has to work out alone what to do first, what is due when, and who to meet. Onboarding Metro reads those guides with IBM Granite and answers that for them:

1. **What do I need to do?** Every task in every guide is pulled out: accounts to set up, people to meet, policies to sign. Each one links back to the page it came from.
2. **In what order?** Tasks are sorted by day across the first two weeks and filtered to the new hire's role. Tasks that appear in several guides are merged into one step.
3. **Step by step.** The route is drawn as a subway map with three lines (**Tools**, **People** and **Policies**). Each line has its own train, sitting on that line's next stop, so IT setup, meeting people and policy training run in parallel. The route opens day by day: a stop waits until its day comes or the earlier days are done, and a stop left past its day gets a red "late" pill, counted from the new hire's start date in business days.

Where two guides disagree (say, two-factor setup "on Day 1" in one and "within the first week" in another), the app flags it so HR can settle it before anyone follows the wrong rule.

Onboarding is not run by HR alone, so Granite also names an **owner** for every step: HR, IT, the hiring manager or an onboarding buddy. A manager or buddy can review just their own steps. Once new hires follow the route, HR sees **where they get stuck**, with a short Granite summary that may only use numbers from the real progress data.

> **The AI proposes; a human confirms.** HR settles conflicts and checks flagged items, then publishes the route. A conflict HR leaves open shows "Confirm with HR" to the new hire.

Built with **IBM Bob** as the primary development tool, **IBM Granite** for document understanding, and **Docling** for PDF parsing.

**Built for the AI Builders Challenge – North America, AI for Business track.** Granite runs locally through Ollama, so a company's onboarding documents never leave its own machines. The same pipeline can also call Granite on IBM watsonx.ai: set `LLM_PROVIDER=watsonx` and add a watsonx.ai API key and project ID. We developed and evaluated on local Ollama; the watsonx.ai path is covered by unit tests with a mocked client and has not been run with a real watsonx.ai key, because the IBM Cloud sign-up failed with an error on IBM's side during the challenge. It uses IBM's `ibm-watsonx-ai` SDK and calls `ibm/granite-4-h-small` by default (`WATSONX_MODEL`), which watsonx.ai lists in us-south as of December 2026.

**Demo video (3 min):** https://youtu.be/k3g79oWnLiE

**View-only demo:** https://handue.github.io/onboarding-metro/ — the frontend only, with no backend. It opens on the result of a real run on the sample documents, so you can settle the conflicts as HR, publish, and follow the route as a new hire in your browser. The AI pipeline (Docling + IBM Granite) is not hosted there, so uploading and processing documents are turned off; to run the full app with the AI, see [Run it](#run-it). Progress in the demo is kept only in your browser.

---

## What it does

| Who | What they see |
|---|---|
| **HR / Admin** | Upload the company's PDFs (or use the samples) → watch Docling parse and Granite extract each document live → review a proposed route: conflicts side by side with both quotes, items the AI is unsure about, who owns each step, and what the AI did → publish. After publishing, see where new hires get stuck, ask Granite for a summary, and download it as a PDF report. |
| **Hiring manager / buddy** | Choose "Reviewing as" to see only the steps they own; the rest of the map is dimmed. |
| **New hire** | Enter a name, pick a role (Engineer, Designer or Sales) and a start date → follow the route day by day, one train per line; late stops are flagged. Each station lists its tasks, its owner, and the quote, document and page each one came from, with a **View original** link that opens the PDF at that page. **Add to calendar** exports the route as an .ics file. Stuck on a step? Tap the train and **Ask the guides**: Granite answers only from the published guides, with the source page. Progress is saved and reported to HR. |

| HR settles a conflict | The new hire follows the route |
|---|---|
| ![Two guides disagree on the 2FA deadline; both quotes side by side with View original](docs/screenshots/conflict.png) | ![Engineer route: one train per line on its next stop, a Day 2 stop waiting, HR's decision, and the tasks to tick off](docs/screenshots/new-hire.png) |

![Ask the guides: the two-factor deadline answered from IT_Setup_Guide.pdf, page 1, with the quote, HR confirmed and View original](docs/screenshots/chat.png)

The upload screen with the five sample guides: [docs/screenshots/upload.png](docs/screenshots/upload.png).

### The AI work behind the map

1. **Parse.** Docling converts each PDF to structured text, keeping headings, lists and tables, with page numbers.
2. **Extract.** Granite reads one document at a time and returns onboarding tasks as JSON (constrained by a JSON schema on Ollama; validated against the same schema, with one retry, on watsonx.ai). Each task includes a day, a line, roles, and the exact quote and page it came from.
3. **Verify.** Code checks every quote against the cited page: the whole quote, or each of its sentences, must match at 90% or more. A verified quote is replaced with the page's own words. If the cited page fails, the other pages are searched and the page is corrected. Quotes that match below 80%, or that were found on a different page, and days below 1 are flagged for review rather than trusted; every quote shows its match score; tasks after day 14 are left out of the two-week route.
4. **Merge.** Granite groups the same task described in different documents into one station that keeps every source. These are the interchanges on the map.
5. **Detect conflicts.** Rules pick candidate pairs whose sources disagree on a day or a rule, and Granite reads both quotes and confirms which are real conflicts.
6. **Assign owners.** Granite reads each station and names who makes sure it happens (HR, IT, hiring manager or buddy), giving a reason first; a keyword rule is the fallback when the model cannot be reached.
7. **Build the map.** Stations are ranked (tasks found in several documents first, then role-specific, unflagged, larger and earlier ones) and the top 20 are placed on a fixed, hand-designed line geometry. Lower-ranked tasks are folded into the most related station instead of being dropped.

After publishing, **insights** count, for each step, how many new hires are past its day without finishing it. Granite turns the top steps into a two- or three-sentence note for HR; code checks that every number in the note appears in the data (or in the cited source), and hides the note otherwise. HR can download the note and the stuck steps as a PDF report (fpdf2); the same number check runs before the note is printed.

**Ask the guides.** A new hire's question is matched to the most relevant passages of the published guides (word overlap with stems and a few synonyms). Granite answers only from those passages, in at most three sentences, and names the passage it used. Code then checks the answer: the quote must be on the cited page, and unless the answer nearly copies the page, a second Granite call checks that the page supports it. Where HR settled a conflict, the answer uses HR's choice; where two guides still differ on an amount, the answer says so and points to HR. If no passage supports an answer, the app says it couldn't find it in the guides instead of guessing.

Every number on the screen comes from this pipeline. If the model cannot be reached, the app shows a prebuilt sample map and labels it as sample data.

```mermaid
flowchart LR
  A[PDFs] --> B[Docling<br/>parse]
  B --> C[Granite<br/>extract per document]
  C --> D[Quote and day<br/>verification]
  D --> E[Granite<br/>merge duplicates]
  E --> F[Conflict candidates<br/>+ Granite confirmation]
  F --> O[Granite<br/>owner per step]
  O --> G[Metro map]
  G --> H{HR review}
  H -->|publish| I[New hire route]
  I --> J[Progress]
  J --> K[Granite<br/>where hires get stuck]
```

---

## Results

The five sample documents describe a fictional company, Northwind Labs. They come with a hand-written answer key (`backend/eval/ground_truth.json`) that includes three deliberately planted conflicts. Running `/api/extract` on the samples scores the result automatically. The full report is in `backend/eval/REPORT.md`.

| Measure | Result |
|---|---|
| Expected tasks that appear on the map | **17–18 of 18** |
| Planted conflicts caught | **2–3 of 3** (the leave-notice conflict was caught in one of three runs) |
| Quotes verified against the cited page (≥ 90% match) | **97%** (98 of 101 across the three runs) |
| Tasks matched to a station of their own | 13–14 of 18 (the rest are folded into a related station) |
| Extra conflicts raised that are not in the answer key | 1–2 per run (HR dismisses them in review) |
| Stations flagged for human review | 0 stations |

*Model: `granite3.3:8b` through Ollama with a fixed seed; three runs on 2026-11-25. Local runs still vary slightly, so the table gives the range.* The prompt asks Granite to copy one sentence or list item exactly, without words from headings; each quote is then checked against its page, and the app shows the page's own words (joined by "…" when a quote spans several sentences) instead of the model's copy. Quotes that add words not on the page stay flagged. Uploaded company documents have no answer key, so they are never scored. The app shows the flagged items and the sources instead.

---

## Path to production

This is a working proof of concept. For a real deployment we would change:

| Today (prototype) | Production |
|---|---|
| Published map stored as a JSON file, uploaded PDFs as files on the server | PostgreSQL or Db2, one schema per company |
| New-hire progress in the browser, reported to a JSON file on the server; a new hire is identified by the name they type | Progress stored per employee in the database, linked to their company account |
| One admin, no login; a header switch between Admin and New hire views | Company SSO (SAML / OIDC), with separate roles for HR and employees |
| Granite through local Ollama on one machine | Granite on the company's own GPU servers, so documents never leave the company, or on IBM watsonx.ai |
| Re-run the whole set when documents change | Re-extract only the changed document and show a diff of the route |

The pipeline, the schemas and the review flow stay as they are.

---

## Run it

### Prerequisites

- Python 3.11 or 3.12
- Node 18+ and npm
- One LLM provider:
  - **Ollama** (local): `ollama pull granite3.3:8b`
  - **IBM watsonx.ai**: an API key and a project ID

### Setup

```bash
python3.12 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
(cd frontend && npm install)
cp .env.example .env
```

Edit `.env` to pick the provider:

| Provider | Settings |
|---|---|
| Ollama (default) | `LLM_PROVIDER=ollama`, `OLLAMA_MODEL=granite3.3:8b` |
| watsonx.ai | `LLM_PROVIDER=watsonx`, plus `WATSONX_API_KEY`, `WATSONX_PROJECT_ID` and `WATSONX_URL`; `WATSONX_MODEL` defaults to `ibm/granite-4-h-small` |

Never commit a `.env` file with real credentials.

### Start

```bash
./dev.sh
```

Open http://localhost:5600. The backend runs on port 8600. If those ports are taken:

```bash
BACKEND_PORT=9600 FRONTEND_PORT=5700 ./dev.sh
```

On the first screen, choose **Use sample documents** or **Upload your PDFs** (up to 10 PDFs, 15 MB each), then **Generate the map**.

---

## Tests

```bash
backend/.venv/bin/pytest backend/          # 321 tests
backend/.venv/bin/ruff check backend/
(cd frontend && npx vitest run)            # 160 tests
(cd frontend && npm run lint && npm run build)
```

The test suite never calls a real model.

---

## Project layout

```
backend/
  main.py              FastAPI app: SSE streams for parse and extract, publish, documents, upload, progress, insights
  pipeline/            parse (Docling), llm (Ollama / watsonx), extract, consolidate, conflicts, merge, owners, insights, validate, match, documents
  schemas/             JSON schemas for model output and the map
  eval/                evaluate.py, ground_truth.json, REPORT.md
  data/pdfs/           the five Northwind Labs sample PDFs
  scripts/             sample tooling, including make_pdfs.py and check_pdfs.py (regenerate and verify the samples; needs requirements-dev.txt)
frontend/
  src/layout/          fixed metro geometry, station placement, label collision avoidance
  src/components/      MapBoard, StationPanel, ReviewDock, EvalCard, AiWorkCard, UploadDock, ProcessingDock
  src/store/           Zustand stores
docs/screenshots/      screenshots used in this README
```

---

## How it was built

Onboarding Metro was built with **IBM Bob** (Bob Shell) as the primary development tool. The work was split into small, scoped tasks: one feature, a short list of files, and an exact test command to run. Bob wrote the pipeline, the API, the evaluation, the Ask the guides chat, the PDF report and the app's core components, and ran each task's tests before reporting back. Each result was reviewed, run against the real documents, and fed back to Bob as the next fix. More detail: [docs/built-with-ibm-bob.md](docs/built-with-ibm-bob.md), and excerpts of eleven real Bob sessions in [docs/bob-sessions.md](docs/bob-sessions.md).

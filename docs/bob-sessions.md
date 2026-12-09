# Building Onboarding Metro with IBM Bob: session excerpts

IBM Bob, through Bob Shell, was the primary development tool for Onboarding Metro. The app was built as about 60 small, scoped Bob tasks: each named one feature, the files to touch and the exact test command. Bob implemented the task and ran the tests before reporting back; we ran the result on the real documents, and what we found became the next task. The overview is in [built-with-ibm-bob.md](built-with-ibm-bob.md).

Below are eleven real sessions, one per major feature, in the order they were built. Each image is an excerpt of that session's log: the lines are copied as they appear, with long runs of similar tool calls condensed into one grey line and file paths shown relative to the repository.

| # | Date (UTC) | Task | Result | Time |
|---|---|---|---|---|
| 1 | 2026-11-24 | Conflict detection: rules find candidates, Granite confirms | All 19 tests pass. | 53.5s |
| 2 | 2026-11-24 | HR review screen: settle conflicts, check flagged stops, publish | All 23 tests pass and no TypeScript errors. | 2m 8s |
| 3 | 2026-11-24 | Accuracy evaluation against the answer key | All 20 tests pass. | 1m 60s |
| 4 | 2026-11-25 | Quote verification, sentence by sentence | All 50 tests pass. | 1m 39s |
| 5 | 2026-11-25 | A stricter quote rule in the Granite prompt | All 13 tests pass. | 14.3s |
| 6 | 2026-12-03 | An owner for every station | All 42 tests pass. | 3m 9s |
| 7 | 2026-12-03 | Where new hires get stuck, with a Granite summary | 31 tests pass, ruff clean. | 1m 30s |
| 8 | 2026-12-08 | Ask the guides: the backend that answers only from the guides | Bob built it; 27 tests pass. Small line-length fixes done by hand. | 2m 21s |
| 9 | 2026-12-08 | Ask the guides: the chat panel and the train character | All 14 tests pass and no TypeScript errors. | 1m 58s |
| 10 | 2026-12-08 | Ask the guides says so when two guides disagree | Tests pass, ruff clean. | 1m 17s |
| 11 | 2026-12-08 | The PDF report for HR | Bob built it; the report tests pass. One small lint fix done by hand. | 1m 53s |

## 1. Conflict detection: rules find candidates, Granite confirms

**Task given to Bob:** conflict detection (rule-based candidates, then one Granite confirmation per candidate)  
**Result:** All 19 tests pass. DONE in 53.5s, 7 tool calls.

Rules pick out stations whose sources disagree on a day or a rule, and Granite reads both quotes to confirm each candidate; confirmed conflicts wait for HR. Bob read only the parts of the code it needed, wrote the module and its tests, wired it into the pipeline, and the tests passed on the first run.

![Bob Shell session log: Conflict detection: rules find candidates, Granite confirms](bob-sessions/01-19-conflicts.png)

## 2. HR review screen: settle conflicts, check flagged stops, publish

**Task given to Bob:** Admin review screen (resolve conflicts, check flagged stations, publish) and the Admin / New hire demo toggle  
**Result:** All 23 tests pass and no TypeScript errors. DONE in 2m 8s, 26 tool calls.

The Admin screen where HR settles conflicts, approves flagged stations and publishes the route, plus the Admin / New hire switch. When the first test run failed, Bob found the cause (a test helper missing fields, then an ambiguous query) and fixed it itself.

![Bob Shell session log: HR review screen: settle conflicts, check flagged stops, publish](bob-sessions/02-22-review-dock.png)

## 3. Accuracy evaluation against the answer key

**Task given to Bob:** accuracy evaluation against the ground truth (script, summary JSON, report, API)  
**Result:** All 20 tests pass. DONE in 1m 60s, 24 tool calls.

Scores each run against the hand-written answer key and serves the result at GET /api/eval-summary. This is how the results in the video were measured. Bob diagnosed two failing tests, fixed a fuzzy name match and a rounding tolerance, and finished with all 20 tests passing.

![Bob Shell session log: Accuracy evaluation against the answer key](bob-sessions/03-24-eval.png)

## 4. Quote verification, sentence by sentence

**Task given to Bob:** verify quotes sentence by sentence and show the page's own words  
**Result:** All 50 tests pass. DONE in 1m 39s, 14 tool calls.

Real runs showed Granite joining two or three sentences into one quote, so quotes now are checked one sentence at a time, and a matched station shows the page's own words. Bob caught that a max() in the scoring would let a made-up second sentence through and switched it to min().

![Bob Shell session log: Quote verification, sentence by sentence](bob-sessions/04-34-quote-snap.png)

## 5. A stricter quote rule in the Granite prompt

**Task given to Bob:** make the extraction prompt stop stitching quotes  
**Result:** All 13 tests pass. DONE in 14.3s, 5 tool calls.

The other half of the quote fix: the extraction prompt now asks Granite to copy one sentence or list item exactly. With this and the previous task, verified quotes went from 52% to 97% without loosening the check.

![Bob Shell session log: A stricter quote rule in the Granite prompt](bob-sessions/05-35-quote-verbatim.png)

## 6. An owner for every station

**Task given to Bob:** Granite assigns an owner to every station (HR, Manager, Buddy or IT)  
**Result:** All 42 tests pass. DONE in 3m 9s, 12 tool calls.

Granite names who makes sure each step happens: HR, IT, the hiring manager or a buddy, with keyword rules as a fallback. (A later task, 45b, moved it to one Granite call per station for accuracy.) All 42 tests passed on the first run.

![Bob Shell session log: An owner for every station](bob-sessions/06-45-owners.png)

## 7. Where new hires get stuck, with a Granite summary

**Task given to Bob:** store each new hire's progress, and show HR where new hires get stuck (with a Granite summary)  
**Result:** 31 tests pass, ruff clean. DONE in 1m 30s, 22 tool calls.

Saves each new hire's progress and shows HR the steps where new hires fall behind, with a short Granite note that is shown only if every number in it matches the data. Bob fixed a wrong test assertion and the lint errors on its own.

![Bob Shell session log: Where new hires get stuck, with a Granite summary](bob-sessions/07-47-insights-api.png)

## 8. Ask the guides: the backend

**Task given to Bob:** "Ask the guides" backend: a new hire asks a question, Granite answers only from the company's own guides, with the source page  
**Result:** Bob built the backend and its tests; 27 tests pass. The run reached its cost limit at the very end, so a few long lines were wrapped by hand. 2m 21s, 30 tool calls.

Bob wrote `pipeline/ask.py` (loading the guides, splitting them into passages, retrieval, HR decisions, the station the question is about) and `POST /api/ask`, with tests. Later Bob tasks (52 to 55) tightened retrieval and grounding after a live sweep of 30 questions.

![Bob Shell session log: Ask the guides backend](bob-sessions/08-49-ask-api.png)

## 9. Ask the guides: the chat panel

**Task given to Bob:** "Ask the guides" chat panel for new hires, with a small train character  
**Result:** All 14 tests pass and no TypeScript errors. DONE in 1m 58s, 30 tool calls.

The panel, its store and API client, and the train character that opens it. Bob found test state leaking between tests and a text match split across elements, and fixed both.

![Bob Shell session log: Ask the guides chat panel](bob-sessions/09-50-ask-panel.png)

## 10. Ask the guides says so when two guides disagree

**Task given to Bob:** "Ask the guides" says so when two guides disagree  
**Result:** Tests pass, ruff clean. DONE in 1m 17s, 17 tool calls.

When an answer's amount differs from another guide's sentence on the same topic, the answer shows both sources and tells the new hire to confirm with HR.

![Bob Shell session log: guides that disagree](bob-sessions/10-56-ask-differs.png)

## 11. The PDF report for HR

**Task given to Bob:** HR can download the stuck-steps summary as a real PDF report (backend only)  
**Result:** Bob built the report, the endpoint and the tests; the report tests pass. The run reached its cost limit at the very end, so one small lint fix was done by hand. 1m 53s, 21 tool calls.

`pipeline/report.py` builds a US Letter PDF with fpdf2: the Granite summary (only if every number in it matches the data), where new hires get stuck, who follows up, and what the guides say. Bob looked up fpdf2's table API when its first try failed and fixed it. A follow-up Bob task (58) added the Download PDF report button.

![Bob Shell session log: the PDF report for HR](bob-sessions/11-57-pdf-report.png)

# How Onboarding Metro was built with IBM Bob

IBM Bob (Bob Shell) was the primary development tool for Onboarding Metro. Bob wrote the code: the document pipeline, the API, the evaluation, the metro map, the review and new-hire screens, the Ask the guides chat and the PDF report, together with the tests for each of them.

## How we worked with Bob

Every change went through the same short loop.

1. **Scope one task.** One feature or one fix, the few files it touches, the exact behaviour, and the test command that proves it works.
2. **Bob builds it.** Bob wrote the code and the tests, ran the tests, and reported back when they passed.
3. **Run it for real.** The result was run against the real sample documents with IBM Granite, and checked on the screen.
4. **Feed back.** Anything that was off became the next small task for Bob.

Small tasks kept each change easy to check and kept Bob's runs short and focused. Over the project this loop ran about 60 times.

## What Bob built

| Area | What Bob built |
|---|---|
| **Document parsing** | The Docling step that turns each PDF into text with headings, lists, tables and page numbers, with a cache so unchanged documents are not parsed again. |
| **Task extraction** | The IBM Granite step that reads one document at a time and returns onboarding tasks as JSON, held to a JSON schema, for local Ollama and for IBM watsonx.ai. |
| **Quote verification** | The check that every quote really is on the cited page, sentence by sentence, and that corrects the page or flags the task when it is not. |
| **Merging** | Grouping the same task from different documents into one station (the interchanges on the map). |
| **Conflict detection** | Rules that find sources disagreeing on a day or a rule, and the Granite step that confirms which are real conflicts. |
| **Owners** | The Granite step that names who makes sure each step happens (HR, hiring manager, onboarding buddy or IT), with a rule-based fallback. |
| **Map building** | Ranking the tasks and placing the top 20 on the fixed metro geometry, folding the rest into related stations. |
| **Evaluation** | The answer key for the sample company and the scoring that produces the results table in the README. |
| **API** | The FastAPI endpoints: live parse and extract streams, upload, documents, publish, progress and insights. |
| **HR review** | Conflicts side by side with both quotes, items to check, owner review by HR, manager or buddy, and publishing. |
| **New-hire route** | Day-by-day stops, one train per line, late stops, the "Up next" tag, sources with a View original link, and calendar export. |
| **Insights** | "Where new hires get stuck" for HR, with a short IBM Granite summary that may only use numbers from the data. |
| **Ask the guides** | The chat for new hires: retrieval over the published guides, a Granite answer from those passages only, the quote and page checks, HR's decisions on conflicts, a note when guides disagree, and the panel with the train character. |
| **PDF report** | The HR report built with fpdf2 (summary, stuck steps, who follows up, what the guides say) and the Download PDF report button. |
| **View-only demo** | The frontend-only build for GitHub Pages. |

## Examples of the loop

- **Quote verification.** Early runs verified only about half of Granite's quotes against their pages. Bob added sentence-level matching, a stricter extraction prompt and page correction over several tasks; the share of verified quotes rose to 97%.
- **Day-by-day route.** The first route showed every stop at once. Bob added the onboarding calendar (start date, business days, late stops) and one train per line, so a new hire sees what is due today.
- **"Up next" tag.** The tag sometimes covered a neighbouring label. Bob wrote a small placement module that measures the free side of each label, with tests for each case.

## Tests

Bob ran each task's tests before reporting back. The project has backend tests (pytest) and frontend tests (Vitest); none of them call a real model, so they run in seconds. See [Tests](../README.md#tests) in the README.

## Session excerpts

Eleven real Bob Shell sessions, one per major feature, with an excerpt of each log: [bob-sessions.md](bob-sessions.md).

from __future__ import annotations

import json
import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from pipeline.conflicts import (
    detect_conflicts,
    find_candidates,
    link_conflicting_groups,
    merge_near_duplicates,
)
from pipeline.consolidate import consolidate
from pipeline.extract import extract_document
from pipeline.llm import ModelUnreachableError, provider_info
from pipeline.merge import build_map, build_stations_by_id

logger = logging.getLogger(__name__)

_BACKEND = Path(__file__).parent
_SAMPLE_MAP = _BACKEND / "data" / "sample_map.json"
_EXTRACTED_MAP = _BACKEND / "data" / "extracted_map.json"
_PUBLISHED_MAP = _BACKEND / "data" / "published_map.json"
_PROGRESS = _BACKEND / "data" / "progress.json"
_PARSED_DIR = _BACKEND / "data" / "parsed"
_EVAL_DIR = _BACKEND / "eval"
_EVAL_SUMMARY = _EVAL_DIR / "summary.json"


@asynccontextmanager
async def _lifespan(app: FastAPI):
    """Warm the Docling converter at startup so the first document is not slow.

    The converter is built in a worker thread to avoid blocking the event loop.
    Tests that do not need a real converter mock ``pipeline.parse._get_converter``
    or ``pipeline.parse._live_parse``; the import of ``_get_converter`` is deferred
    inside the thread so test patches applied before the server starts take effect.
    """
    import asyncio
    import threading

    _ready = threading.Event()

    def _warm():
        try:
            from pipeline.parse import _get_converter  # noqa: PLC0415

            _get_converter()
        except Exception:
            pass  # Non-fatal — parsing still works; first document will be slower.
        finally:
            _ready.set()

    t = threading.Thread(target=_warm, daemon=True)
    t.start()

    # Yield control to FastAPI immediately; warm-up runs concurrently.
    # We do NOT await completion — the server starts accepting requests at once.
    # parse_pdf itself is threaded so it will just wait if the converter is still
    # being initialised (the lock in _get_converter handles that safely).
    await asyncio.sleep(0)
    yield


app = FastAPI(title="Onboarding Metro API", lifespan=_lifespan)

_frontend_port = os.environ.get("FRONTEND_PORT", "5600")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        f"http://localhost:{_frontend_port}",
        f"http://127.0.0.1:{_frontend_port}",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/sample-map")
def sample_map() -> dict:
    """Return the pre-built sample map (backend/data/sample_map.json)."""
    from fastapi import HTTPException  # noqa: PLC0415
    from fastapi.responses import JSONResponse  # noqa: PLC0415

    try:
        data = json.loads(_SAMPLE_MAP.read_text())
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="sample_map.json not found")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return JSONResponse(content=data)


@app.post("/api/publish")
def publish_map(request: dict) -> JSONResponse:
    """Validate and persist the reviewed map."""
    from fastapi import HTTPException  # noqa: PLC0415

    from pipeline.validate import MapValidationError, assert_valid_map  # noqa: PLC0415

    try:
        assert_valid_map(request)
    except MapValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=[{"path": issue.path, "message": issue.message} for issue in exc.issues],
        )

    stations_count = len(request.get("stations", []))
    published_at = datetime.now(UTC).isoformat()

    _PUBLISHED_MAP.parent.mkdir(parents=True, exist_ok=True)
    tmp = _PUBLISHED_MAP.with_suffix(".tmp")
    tmp.write_text(json.dumps(request, indent=2))
    os.replace(tmp, _PUBLISHED_MAP)

    return JSONResponse(
        content={"published": True, "stations": stations_count, "published_at": published_at}
    )


@app.get("/api/map")
def get_published_map() -> JSONResponse:
    """Return the published map, or 404 if none has been published yet."""
    from fastapi import HTTPException  # noqa: PLC0415

    try:
        data = json.loads(_PUBLISHED_MAP.read_text())
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="No published map yet")
    return JSONResponse(content=data)


@app.get("/api/parse")
def parse_pdfs() -> StreamingResponse:
    """Stream SSE events as Docling parses each PDF.

    Event order:
        {"type":"start","total":5}
        {"type":"doc_started","filename":...,"index":i}
        {"type":"doc_done","filename":...,"index":i,"pages":N,
         "status":"parsed|cached|error","cached":bool,"seconds":float,"error":null|"..."}
        {"type":"done","parsed":k,"cached":c,"errors":e,"seconds":total}
    """
    from pipeline.parse import parse_all

    def _event_stream():
        for event in parse_all():
            if event["type"] == "done":
                print(
                    f"[parse] all done — parsed={event['parsed']} "
                    f"cached={event['cached']} errors={event['errors']} "
                    f"total={event['seconds']}s",
                    flush=True,
                )
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/extract")
def extract_map() -> StreamingResponse:
    """Stream SSE events while running extraction + consolidation + merge.

    Event order:
        {"type":"start","total":N,"provider":"ollama|watsonx","model":"..."}
        {"type":"doc_started","filename":...,"index":i}
        {"type":"doc_done","filename":...,"index":i,"stations":n,
         "needs_review":k,"seconds":s,"status":"ok|unusable"}
        {"type":"consolidate_started"}
        {"type":"consolidate_done","groups":g,"fallback":bool,"seconds":s}
        {"type":"done","sample":false,"map":<MapData>,"dropped":[...],"seconds":total}

    On model unreachable or all unusable:
        {"type":"done","sample":true,"map":<sample_map.json>,"reason":"..."}
    """
    import queue

    q: queue.Queue = queue.Queue()

    def _worker() -> None:
        t0 = time.monotonic()
        pinfo = provider_info()

        def _emit(event: dict) -> None:
            q.put(json.dumps(event))

        # --- Collect parsed docs ---
        parsed_docs: list[dict] = []
        for p in sorted(_PARSED_DIR.glob("*.json")):
            try:
                parsed_docs.append(json.loads(p.read_text()))
            except Exception:
                pass

        total = len(parsed_docs)
        _emit(
            {
                "type": "start",
                "total": total,
                "provider": pinfo["provider"],
                "model": pinfo.get("model", ""),
            }
        )

        if total == 0:
            # No parsed data — serve sample
            _serve_sample(_emit, "No parsed documents found in data/parsed/")
            q.put(None)
            return

        # --- ai_stats accumulator ---
        ai_stats: dict = {
            "documents": total,
            "pages": sum(d.get("pages", 0) for d in parsed_docs),
            "tasks_extracted": 0,
            "flagged_at_extraction": 0,
            "out_of_scope": 0,
            "groups_after_merge": None,
            "near_duplicates": None,
            "conflict_candidates": None,
            "conflicts_confirmed": None,
            "absorbed": None,
            "stations": None,
        }

        # --- Extract per document ---
        doc_results: list[dict] = []
        try:
            for i, parsed_doc in enumerate(parsed_docs):
                filename = parsed_doc.get("filename", f"doc{i}.pdf")
                _emit({"type": "doc_started", "filename": filename, "index": i})
                t_doc = time.monotonic()
                try:
                    result = extract_document(parsed_doc)
                except ModelUnreachableError as exc:
                    logger.warning("Model unreachable: %s", exc)
                    _serve_sample(
                        _emit, "The AI model could not be reached, so sample data is shown."
                    )
                    q.put(None)
                    return
                elapsed_doc = round(time.monotonic() - t_doc, 2)
                stations = result.get("stations", [])
                needs_review = sum(1 for s in stations if s.get("status") == "needs_review")
                skipped = result.get("skipped_after_day_14", 0)
                ai_stats["tasks_extracted"] += len(stations)
                ai_stats["flagged_at_extraction"] += needs_review
                ai_stats["out_of_scope"] += skipped
                _emit(
                    {
                        "type": "doc_done",
                        "filename": filename,
                        "index": i,
                        "stations": len(stations),
                        "needs_review": needs_review,
                        "skipped_after_day_14": skipped,
                        "seconds": elapsed_doc,
                        "status": result.get("status", "unusable"),
                    }
                )
                if result.get("status") == "ok":
                    doc_results.append(result)
        except Exception as exc:
            _serve_sample(_emit, f"Extraction error: {exc}")
            q.put(None)
            return

        # --- Check if all unusable ---
        if not doc_results:
            _serve_sample(_emit, "All documents were unusable")
            q.put(None)
            return

        # --- Consolidate ---
        _emit({"type": "consolidate_started"})
        t_con = time.monotonic()
        try:
            groups, fallback, repairs = consolidate(doc_results)
        except ModelUnreachableError as exc:
            logger.warning("Model unreachable during consolidation: %s", exc)
            _serve_sample(_emit, "The AI model could not be reached, so sample data is shown.")
            q.put(None)
            return
        except Exception as exc:
            _serve_sample(_emit, f"Consolidation error: {exc}")
            q.put(None)
            return
        elapsed_con = round(time.monotonic() - t_con, 2)
        ai_stats["groups_after_merge"] = len(groups)
        _emit(
            {
                "type": "consolidate_done",
                "groups": len(groups),
                "fallback": fallback,
                "repairs": repairs,
                "seconds": elapsed_con,
            }
        )

        # --- Link cross-document groups before map build ---
        stations_by_id = build_stations_by_id(doc_results)
        try:
            groups, _nd_count = merge_near_duplicates(groups, stations_by_id)
            groups, _link_stats = link_conflicting_groups(groups, stations_by_id)
            ai_stats["near_duplicates"] = _nd_count
            _emit({"type": "links_done", "near_duplicates": _nd_count, **_link_stats})
        except Exception as _exc:
            logger.exception("link_conflicting_groups failed: %s", _exc)

        # --- Merge ---
        page_texts_by_doc = {d.get("filename", ""): d.get("page_texts", []) for d in parsed_docs}
        try:
            map_data, dropped, absorbed = build_map(
                groups, stations_by_id, provider_info, page_texts_by_doc
            )
        except Exception as exc:
            _serve_sample(_emit, f"Merge error: {exc}")
            q.put(None)
            return

        if dropped:
            logger.warning("build_map dropped %d stations: %s", len(dropped), dropped)

        ai_stats["absorbed"] = len(absorbed)
        ai_stats["stations"] = len(map_data.get("stations", []))

        # --- Conflict detection ---
        try:
            _candidates = sum(1 for s in map_data.get("stations", []) if find_candidates(s))
            _emit({"type": "conflicts_started", "candidates": _candidates})
            map_data, _conflict_stats = detect_conflicts(map_data)
            ai_stats["conflict_candidates"] = _conflict_stats.get("candidates")
            ai_stats["conflicts_confirmed"] = _conflict_stats.get("confirmed")
            _emit({"type": "conflicts_done", **_conflict_stats})
        except Exception as _exc:
            logger.exception("Conflict detection failed: %s", _exc)

        # --- Owners (who makes sure each step happens) ---
        try:
            from pipeline.owners import assign_owners  # noqa: PLC0415

            map_data, _owner_stats = assign_owners(map_data)
            ai_stats["owners_by_model"] = _owner_stats["by_model"]
        except Exception as _exc:
            logger.exception("Owner assignment failed: %s", _exc)

        # Write extracted_map.json
        try:
            map_data["meta"]["ai_stats"] = ai_stats
            _EXTRACTED_MAP.parent.mkdir(parents=True, exist_ok=True)
            _EXTRACTED_MAP.write_text(json.dumps(map_data, indent=2))
        except Exception:
            pass  # Non-fatal

        # Run evaluation only when using sample documents (uploaded sets have no answer key).
        from pipeline.documents import active_set as _active_set  # noqa: PLC0415

        eval_summary: dict | None = None
        if _active_set() == "sample":
            try:
                from eval.evaluate import (  # noqa: PLC0415
                    _load_ground_truth,  # noqa: PLC0415
                    evaluate,
                    write_outputs,
                )

                gt = _load_ground_truth()
                eval_result = evaluate(map_data, gt)
                write_outputs(eval_result, _EVAL_DIR)
                eval_summary = {
                    k: v
                    for k, v in eval_result.items()
                    if k not in ("matched_pairs", "missed", "extra")
                }
            except Exception as _eval_exc:
                logger.error("Evaluation failed (non-fatal): %s", _eval_exc)

        total_seconds = round(time.monotonic() - t0, 2)
        _emit(
            {
                "type": "done",
                "sample": False,
                "map": map_data,
                "dropped": dropped,
                "absorbed": absorbed,
                "seconds": total_seconds,
                "eval": eval_summary,
            }
        )
        q.put(None)

    def _serve_sample(emit_fn, reason: str) -> None:
        try:
            sample = json.loads(_SAMPLE_MAP.read_text())
        except Exception:
            sample = {}
        emit_fn({"type": "done", "sample": True, "map": sample, "reason": reason})

    def _event_stream():
        t = threading.Thread(target=_worker, daemon=True)
        t.start()
        while True:
            item = q.get()
            if item is None:
                break
            yield f"data: {item}\n\n"

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/documents")
def get_documents() -> JSONResponse:
    """List all PDF source documents."""
    from pipeline.documents import active_set, list_documents  # noqa: PLC0415

    return JSONResponse(content={"set": active_set(), "documents": list_documents()})


@app.post("/api/documents")
async def upload_documents(files: list[UploadFile] = File(...)) -> JSONResponse:
    """Upload HR PDFs (multipart field 'files', 1-10 files)."""
    from fastapi import HTTPException  # noqa: PLC0415

    from pipeline.documents import active_set, list_documents, save_uploads  # noqa: PLC0415

    pairs: list[tuple[str, bytes]] = []
    for uf in files:
        data = await uf.read()
        pairs.append((uf.filename or "upload.pdf", data))

    try:
        save_uploads(pairs)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return JSONResponse(content={"set": active_set(), "documents": list_documents()})


@app.post("/api/documents/reset")
def reset_documents() -> JSONResponse:
    """Switch back to the sample document set."""
    from pipeline.documents import active_set, list_documents, use_samples  # noqa: PLC0415

    use_samples()
    return JSONResponse(content={"set": active_set(), "documents": list_documents()})


@app.get("/api/documents/{filename}/file")
def get_document_file(filename: str) -> FileResponse:
    """Serve a source PDF inline so the browser can open it at a specific page."""
    from fastapi import HTTPException  # noqa: PLC0415

    from pipeline.documents import pdf_path  # noqa: PLC0415

    path = pdf_path(filename)
    if path is None:
        raise HTTPException(status_code=404, detail="Unknown document")
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@app.get("/api/eval-summary")
def eval_summary() -> JSONResponse:
    """Return the latest evaluation summary, or 404 if none has been run yet."""
    from fastapi import HTTPException  # noqa: PLC0415

    try:
        data = json.loads(_EVAL_SUMMARY.read_text())
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="No evaluation yet")
    return JSONResponse(content=data)


@app.get("/api/last-map")
def last_map() -> JSONResponse:
    """Return the most recent AI map (before human edits) and its evaluation, or 404.

    Lets the Upload screen reopen the last real result without waiting for a new run.
    """
    from fastapi import HTTPException  # noqa: PLC0415

    try:
        map_data = json.loads(_EXTRACTED_MAP.read_text())
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="No AI map yet")
    try:
        summary = json.loads(_EVAL_SUMMARY.read_text())
    except FileNotFoundError:
        summary = None
    return JSONResponse(content={"map": map_data, "eval": summary})


# ---------------------------------------------------------------------------
# Progress tracking & insights
# ---------------------------------------------------------------------------

import re as _re  # noqa: E402


@app.post("/api/progress")
def save_progress(body: dict) -> JSONResponse:
    """Store a new hire's progress record."""
    from datetime import UTC, datetime  # noqa: PLC0415,I001
    from fastapi import HTTPException  # noqa: PLC0415

    # --- Validate hire_id ---
    hire_id = body.get("hire_id")
    if not isinstance(hire_id, str) or not (1 <= len(hire_id) <= 64):
        raise HTTPException(status_code=422, detail="hire_id must be 1-64 chars")
    if not _re.fullmatch(r"[A-Za-z0-9\-]+", hire_id):
        raise HTTPException(status_code=422, detail="hire_id may only contain A-Z a-z 0-9 -")

    # --- Validate name ---
    name = body.get("name")
    if not isinstance(name, str):
        raise HTTPException(status_code=422, detail="name is required")
    name = name.strip()
    if not (1 <= len(name) <= 60):
        raise HTTPException(status_code=422, detail="name must be 1-60 chars after trimming")

    # --- Validate role ---
    role = body.get("role")
    if not isinstance(role, str) or not role:
        raise HTTPException(status_code=422, detail="role is required")

    # --- Validate start_date ---
    start_date = body.get("start_date")
    if not isinstance(start_date, str) or not _re.fullmatch(r"\d{4}-\d{2}-\d{2}", start_date):
        raise HTTPException(status_code=422, detail="start_date must be YYYY-MM-DD")

    # --- Validate cal_day ---
    cal_day = body.get("cal_day")
    if not isinstance(cal_day, int) or isinstance(cal_day, bool) or not (1 <= cal_day <= 60):
        raise HTTPException(status_code=422, detail="cal_day must be an integer 1-60")

    # --- Validate done / late lists ---
    for field in ("done", "late"):
        val = body.get(field, [])
        if not isinstance(val, list) or len(val) > 50:
            raise HTTPException(status_code=422, detail=f"{field} must be a list of max 50 items")
        for item in val:
            if not isinstance(item, str):
                raise HTTPException(status_code=422, detail=f"{field} items must be strings")

    record = {
        "hire_id": hire_id,
        "name": name,
        "role": role,
        "start_date": start_date,
        "cal_day": cal_day,
        "done": body.get("done", []),
        "late": body.get("late", []),
        "updated_at": datetime.now(UTC).isoformat(),
    }

    _PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    try:
        existing: dict = json.loads(_PROGRESS.read_text())
    except FileNotFoundError:
        existing = {}
    existing[hire_id] = record
    tmp = _PROGRESS.with_suffix(".tmp")
    tmp.write_text(json.dumps(existing))
    os.replace(tmp, _PROGRESS)

    return JSONResponse(content={"saved": True})


@app.get("/api/insights")
def get_insights() -> JSONResponse:
    """Return aggregate insights for HR."""
    from fastapi import HTTPException  # noqa: PLC0415

    import pipeline.insights as insights  # noqa: PLC0415

    try:
        map_data = json.loads(_PUBLISHED_MAP.read_text())
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="No published map yet")

    try:
        raw = json.loads(_PROGRESS.read_text())
        records = list(raw.values())
    except FileNotFoundError:
        records = []

    return JSONResponse(content=insights.aggregate(map_data, records))


@app.post("/api/insights/summary")
def insights_summary() -> JSONResponse:
    """Return aggregate insights plus an LLM summary."""
    from fastapi import HTTPException  # noqa: PLC0415

    import pipeline.insights as insights  # noqa: PLC0415

    try:
        map_data = json.loads(_PUBLISHED_MAP.read_text())
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="No published map yet")

    try:
        raw = json.loads(_PROGRESS.read_text())
        records = list(raw.values())
    except FileNotFoundError:
        records = []

    agg = insights.aggregate(map_data, records)
    summary_text, summary_note = insights.summarize(agg)
    return JSONResponse(content={**agg, "summary": summary_text, "summary_note": summary_note})


@app.post("/api/insights/report")
def insights_report(body: dict) -> JSONResponse:
    """Build and return a PDF progress report."""
    import datetime  # noqa: PLC0415

    from fastapi import HTTPException  # noqa: PLC0415
    from fastapi.responses import Response  # noqa: PLC0415

    import pipeline.insights as insights  # noqa: PLC0415
    from pipeline.report import build_pdf  # noqa: PLC0415

    # --- Validate body ---
    summary = body.get("summary", None)
    summary_note = body.get("summary_note", None)
    if summary is not None and not isinstance(summary, str):
        raise HTTPException(status_code=422, detail="summary must be a string or null")
    if summary_note is not None and not isinstance(summary_note, str):
        raise HTTPException(status_code=422, detail="summary_note must be a string or null")
    if isinstance(summary, str) and len(summary) > 1200:
        raise HTTPException(status_code=422, detail="summary must be at most 1200 chars")
    if isinstance(summary_note, str) and len(summary_note) > 300:
        raise HTTPException(status_code=422, detail="summary_note must be at most 300 chars")

    # --- Load map and progress (same as insights_summary) ---
    try:
        map_data = json.loads(_PUBLISHED_MAP.read_text())
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="No published map yet")

    try:
        raw = json.loads(_PROGRESS.read_text())
        records = list(raw.values())
    except FileNotFoundError:
        records = []

    agg = insights.aggregate(map_data, records)

    # --- Grounding check: drop summary if it contains foreign integers ---
    if summary is not None:
        allowed = insights.allowed_numbers(agg)
        nums = {int(m) for m in _re.findall(r"\b\d+\b", summary)}
        if not nums.issubset(allowed):
            summary = None
            summary_note = "The summary used numbers not in the data, so it was left out."

    today = datetime.date.today()
    map_title = map_data.get("title", "Onboarding")
    pdf_bytes = build_pdf(
        agg,
        title=map_title,
        summary=summary,
        summary_note=summary_note,
        generated=today,
    )

    filename = f"onboarding-report-{today.isoformat()}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.delete("/api/progress")
def clear_progress() -> JSONResponse:
    """Clear all progress records (used before demos)."""
    _PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    tmp = _PROGRESS.with_suffix(".tmp")
    tmp.write_text(json.dumps({}))
    os.replace(tmp, _PROGRESS)
    return JSONResponse(content={"cleared": True})


@app.post("/api/ask")
def ask_guides(body: dict) -> JSONResponse:
    """Answer a new hire's question using only the company's own guide passages."""
    from fastapi import HTTPException  # noqa: PLC0415

    import pipeline.ask as ask  # noqa: PLC0415

    question = body.get("question", "")
    if isinstance(question, str):
        question = question.strip()
    if not isinstance(question, str) or not (3 <= len(question) <= 300):
        raise HTTPException(status_code=422, detail="question must be 3-300 characters")

    try:
        map_data = json.loads(_PUBLISHED_MAP.read_text())
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="No published map yet")

    result = ask.answer(question, ask.load_guides(_PARSED_DIR), map_data)
    return JSONResponse(content=result)

"""Local FastAPI entry point. Run from backend with uvicorn app.main:app."""
import asyncio
from fastapi.responses import FileResponse
import json
import os
import re
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from .agents.data_executor import extract
from .agents.planner import plan
from .agents.profiler import profile_database
from .agents.vis_synthesizer import synthesize
from .harness.environment import sanitize
from .harness.provider import get_provider
from .harness.sandbox import IsolationError
from .harness.vis_verifier import runtime_html

sanitize()
ROOT = Path(__file__).resolve().parents[2]
DATABASE = ROOT / "data" / "sciscinet_subset.duckdb"
RUNS = ROOT / "runs"
EXAMPLES = ROOT / "examples"
RUN_ID = r"^[0-9a-f]{32}$"
app = FastAPI(title="Tidal · OpenAlex workbench")


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=8000)
    parent_id: str | None = Field(default=None, pattern=RUN_ID)


@app.get("/api/profile")
def profile():
    try:
        return profile_database(DATABASE)
    except FileNotFoundError as exc:
        raise HTTPException(503, str(exc)) from exc


@app.get("/api/runtime", response_class=HTMLResponse)
def runtime():
    return HTMLResponse(runtime_html(), headers={
        "Content-Security-Policy": "sandbox allow-scripts allow-downloads",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
    })


@app.get("/api/examples")
def examples():
    """Only expose public, complete sessions. Never enumerate private local runs."""
    cards = []
    for path in sorted(EXAMPLES.glob("*/run.json")):
        key = path.parent.name
        if not re.fullmatch(RUN_ID, key) or path.is_symlink() or path.parent.is_symlink():
            continue
        try:
            item = json.loads(path.read_text())
            if (item["run_id"] != key or item["trace"][-1]["stage"] != "done"
                    or not isinstance(item["query"], str)
                    or not all((path.parent / name).is_file() for name in ("data.json", "data_profile.json"))):
                continue
            card = path.with_name("card.json")
            info = json.loads(card.read_text()) if card.is_file() else {}
            parent = item.get("parent_id")
            if parent is not None and not re.fullmatch(RUN_ID, parent):
                continue
            cards.append({"run_id": key, "query": item["query"], "parent_id": parent,
                          "title": str(info.get("title") or item["query"])[:128],
                          "order": int(info.get("order", 0)),
                          "preview": path.with_name("preview.png").is_file()})
        except (OSError, ValueError, AttributeError, IndexError, KeyError, TypeError):
            continue
    return sorted(cards, key=lambda item: (item["order"], item["run_id"]))


@app.get("/api/examples/{key}/preview")
def preview(key: str):
    if re.fullmatch(RUN_ID, key):
        path = EXAMPLES / key / "preview.png"
        if path.is_file() and not path.is_symlink() and not path.parent.is_symlink():
            return FileResponse(path, media_type="image/png")
    raise HTTPException(404, "Preview not found")


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    if not re.fullmatch(RUN_ID, run_id):
        raise HTTPException(404, "Run not found")
    directory = RUNS / run_id
    if not directory.exists():
        directory = EXAMPLES / run_id
    try:
        result = json.loads((directory / "run.json").read_text())
        result["data"] = json.loads((directory / "data.json").read_text())
        result["profile"] = json.loads((directory / "data_profile.json").read_text())
        return result
    except FileNotFoundError as exc:
        raise HTTPException(404, "Run not found") from exc


def _save(result):
    directory = RUNS / result["run_id"]
    directory.mkdir(parents=True, mode=0o700)
    metadata = result.copy()
    for key, filename in (("data", "data.json"), ("profile", "data_profile.json")):
        (directory / filename).write_text(json.dumps(metadata.pop(key), allow_nan=False))
    # The manifest is the publication boundary. Generated sources remain inert strings.
    pending = directory / "run.tmp"
    pending.write_text(json.dumps(metadata, allow_nan=False))
    os.replace(pending, directory / "run.json")


def _run(request, publish):
    run_id = uuid4().hex
    trace = []

    def event(stage, message, detail=None):
        item = {"stage": stage, "message": message, "run_id": run_id}
        if detail is not None:
            item["detail"] = detail
        return item

    def emit(*args):
        item = event(*args)
        trace.append(item)
        publish(item)

    try:
        emit("profiler", "Inspecting the local dataset.")
        parent = get_run(request.parent_id) if request.parent_id else None
        metadata = profile_database(DATABASE)
        counts = {name: table["rows"] for name, table in metadata["tables"].items()}
        emit("profiler", "Schema and cardinalities ready.", json.dumps(counts))
        emit("planner", "Planning extraction, structure and interactions.")
        provider = get_provider()
        query = request.query
        intent = plan(provider, query, metadata, parent)
        emit("planner", "Analysis plan ready.", json.dumps(intent, ensure_ascii=False))
        source, data, shape = extract(provider, DATABASE, query, intent, metadata, parent, emit)
        emit("data", "Data profile ready.", json.dumps(shape, ensure_ascii=False))
        javascript = synthesize(provider, query, intent, data, shape, parent, emit)
        done = event("done", "Verified visualization saved.")
        _save({"run_id": run_id, "query": query, "parent_id": request.parent_id, "plan": intent, "data": data,
               "profile": shape, "python": source, "javascript": javascript,
               "trace": [*trace, done]})
        publish(done)
    except HTTPException:
        emit("error", "Parent run not found.")
    except IsolationError as exc:
        emit("error", "Python isolation unavailable. Execution stopped.", str(exc))
    except FileNotFoundError:
        emit("error", "Required local file unavailable. Check the dataset and runtime assets.")
    except Exception as exc:
        stage = trace[-1]["stage"] if trace else "query"
        # Provider and browser exceptions can contain launch arguments or private context.
        emit("error", f"The {stage} stage failed ({type(exc).__name__}).",
             "Check the preceding trace, provider setup and local dependencies.")


@app.post("/api/query")
async def query(request: Query):
    async def stream():
        loop = asyncio.get_running_loop()
        queue = asyncio.Queue()

        def publish(item):
            loop.call_soon_threadsafe(queue.put_nowait, item)

        task = asyncio.create_task(asyncio.to_thread(_run, request, publish))
        try:
            while True:
                item = await queue.get()
                yield "data: " + json.dumps(item, allow_nan=False) + "\n\n"
                if item["stage"] in ("done", "error"):
                    break
        finally:
            await task

    return StreamingResponse(stream(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no",
    })

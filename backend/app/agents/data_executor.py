from app.harness import sandbox
from .planner import Output, ask
from .profiler import profile_data


class Analysis(Output):
    python: str


def extract(provider, path, query, plan, metadata, parent, emit):
    if parent and plan["reuse_data"]:
        emit("data", "Reusing the previous verified dataset.", parent["run_id"])
        return parent["python"], parent["data"], parent["profile"]

    previous = None
    if parent:
        previous = {key: parent[key] for key in ("query", "profile", "python")}
    repair = None
    for attempt in range(1, 5):
        emit("data", f"Preparing Python analysis (attempt {attempt}/4).")
        source = ""
        try:
            source = ask(provider, Analysis, """Write executable Python 3.12 as python, no fences.
Assign the final nonempty JSON object or list to data, using only native finite JSON types.
Query the already-open read-only DuckDB connection con via con.execute(sql).fetchall() or
.df(). The variable previous contains the prior JSON or None. Prefer a reproducible full
query if more data is needed. Preloaded: pd, np, nx, scipy (stats, sparse, spatial, optimize,
cluster), math, json, duckdb. Only preloaded modules work. No file I/O, external access,
new connections, subprocesses, threads, package installation, printing or network.
Do not fabricate observations. Keep output compact, below 6 MiB and practical for responsive
browser rendering. Use stable identifiers, explicit units, and handle missing values. Apply
deterministic ordering (including a unique tie-breaker) to all output collections.
For related entities retain stable IDs, readable names, native hierarchy and raw weights.
Avoid database writes. Follow the plan. If given an error, correct the entire program.""",
                         query=query, plan=plan, database=metadata, previous=previous,
                         repair=repair).python
            emit("data", "Running Python in isolation.", source)
            data = sandbox.execute(path, source, parent["data"] if parent else None)
            profile = profile_data(data)
            return source, data, profile
        except ValueError as exc:
            detail = str(exc)[:3500]
            emit("data", f"Analysis attempt {attempt} failed.", detail)
            repair = {"python": source, "error": detail}
    raise RuntimeError("Analysis failed after three repairs. See the data trace.")

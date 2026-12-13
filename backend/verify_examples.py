"""Recompute saved examples and re-render their modules without requesting a model."""
from app.harness.environment import sanitize

sanitize()

import json
import re

from app.agents.profiler import profile_data
from app.harness.sandbox import execute
from app.harness.vis_verifier import verify
from app.main import DATABASE, EXAMPLES, RUN_ID


def check(directory=EXAMPLES, database=DATABASE):
    paths = {p.parent.name: p for p in directory.glob("*/run.json")
             if re.fullmatch(RUN_ID, p.parent.name)}
    if not paths:
        raise ValueError("No saved examples found")
    done = {}
    visiting = set()

    def visit(key):
        if key in done:
            return done[key]
        if key in visiting or key not in paths:
            raise ValueError(f"Missing or circular parent for {key}")
        visiting.add(key)
        path = paths[key]
        record = json.loads(path.read_text())
        if record["run_id"] != key or record["trace"][-1]["stage"] != "done":
            raise ValueError(f"Incomplete run {key}")
        data = json.loads(path.with_name("data.json").read_text())
        summary = json.loads(path.with_name("data_profile.json").read_text())
        if profile_data(data) != summary:
            raise ValueError(f"Data profile mismatch in {key}")
        parent = visit(record["parent_id"]) if record.get("parent_id") else None
        if record["plan"]["reuse_data"]:
            if parent is None or record["python"] != parent["python"]:
                raise ValueError(f"Missing or changed parent analysis for {key}")
            actual = parent["data"]
            action = "reused parent"
        else:
            previous = parent["data"] if parent is not None else None
            actual = execute(database, record["python"], previous)
            action = "recomputed"
        if actual != data:
            raise ValueError(f"Saved data differ from the calculation in {key}")
        report = json.loads(verify(record["javascript"], actual))
        print(f"{key}  {action}  visible marks {report['visible']} / {report['compact']['visible']}")
        visiting.remove(key)
        done[key] = {"python": record["python"], "data": actual}
        return done[key]

    for key in sorted(paths):
        visit(key)
    return len(done)


if __name__ == "__main__":
    print(f"{check()} examples verified")

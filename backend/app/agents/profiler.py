"""Profile the actual database and the JSON returned by an analysis."""
import math
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import duckdb


def _quote(name):
    return '"' + name.replace('"', '""') + '"'


def profile_database(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError("Dataset unavailable. Expected data/sciscinet_subset.duckdb")
    return _inspect(path, path.stat().st_mtime_ns, path.stat().st_size)


@lru_cache(maxsize=2)
def _inspect(path, mtime, size):
    tables = {}
    ids = defaultdict(list)
    with duckdb.connect(str(path), read_only=True, config={
        "enable_external_access": False, "threads": 2,
    }) as con:
        for (name,) in con.execute("SHOW TABLES").fetchall():
            table = _quote(name)
            columns = {}
            aggregations = ["count(*)"]
            for key, kind, *_ in con.execute(f"DESCRIBE {table}").fetchall():
                col = _quote(key)
                stats = {"type": kind, "nulls": None, "distinct": None}
                aggregations.extend([f"count(*) - count({col})", f"count(DISTINCT {col})"])
                if re.match(r"^(U?(TINY|SMALL|BIG|HUGE)?INT|FLOAT|DOUBLE|DECIMAL)", kind):
                    aggregations.extend([f"min({col})::DOUBLE", f"max({col})::DOUBLE"])
                    stats.update(min=None, max=None)
                if key.endswith("_id"):
                    ids[key].append(name)
                columns[key] = stats
            values = iter(con.execute(f"SELECT {', '.join(aggregations)} FROM {table}").fetchone())
            count = next(values)
            for stats in columns.values():
                for key in list(stats)[1:]:
                    value = next(values)
                    stats[key] = None if isinstance(value, float) and not math.isfinite(value) else value
                stats["unique"] = bool(count and not stats["nulls"] and stats["distinct"] == count)
            tables[name] = {"rows": count, "columns": columns}

    joins = {key: names for key, names in ids.items() if len(names) > 1}
    edges = {}
    for name, target, key, directed in [
        ("citation_edges", "works", "work_id", True),
        ("coauthor_edges", "authors", "author_id", False),
    ]:
        if ({"source", "target"} <= tables.get(name, {}).get("columns", {}).keys()
                and target in ids[key]):
            edges[name] = {"source_and_target": f"{target}.{key}", "directed": directed}
    hierarchy = [key for key in ("domain", "field", "subfield", "primary_topic")
                 if key in tables.get("works", {}).get("columns", {})]
    return {"tables": tables, "join_keys": joins, "edges": edges, "works_hierarchy": hierarchy,
            "notes": "Citation edges point from citing to cited work within this corpus. "
                     "CD uses subsequent years through 2025, CD5 the first five subsequent "
                     "years. Zero denominators yield null. Authorships may repeat across institutions. "
                     "Only disruption rows are focal. citation_witnesses stores annual distinct union "
                     "counts for focal or prior works, forward_edges stores direct citers and overlaps. "
                     "This purposive sample is not representative of changes in all scholarship."}


def profile_data(data) -> dict:
    """Inspect sequence lengths and numeric ranges with bounded nested samples."""
    budget = 240

    def describe(value, depth):
        nonlocal budget
        budget -= 1
        if depth > 20:
            raise ValueError("Data nesting exceeds 20 levels")
        if isinstance(value, list):
            result = {"type": "array", "length": len(value)}
            if value and budget > 0:
                result["sample"] = describe(value[0], depth + 1)
                if isinstance(value[0], dict):
                    ranges = {}
                    for key in list(value[0])[:40]:
                        numbers = [r[key] for r in value if isinstance(r, dict)
                                   and type(r.get(key)) in (float, int)]
                        if numbers:
                            ranges[key] = [min(numbers), max(numbers)]
                    if ranges:
                        result["ranges"] = ranges
            return result
        if isinstance(value, dict):
            return {k[:120]: describe(v, depth + 1) for k, v in value.items() if budget > 0}
        return value[:180] if isinstance(value, str) else value

    return {"shape": describe(data, 0)}

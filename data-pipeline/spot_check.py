"""Compare grouped union counts to fully enumerated records in small neighborhoods."""
from collect import SOURCES, focal, page, short
from collections import Counter
from pathlib import Path
import duckdb
import sys


def audit(path):
    papers = {short(w["id"]): w for w in focal()}
    with duckdb.connect(str(path), read_only=True) as db:
        for frame in SOURCES:
            record = db.execute("""
                SELECT work_id, n_i, n_j, n_k, n_i5, n_j5, n_k5
                FROM disruption WHERE sample_frame = ? AND n_i+n_j+n_k BETWEEN 1 AND 400
                ORDER BY work_id LIMIT 1""", [frame]).fetchone()
            if not record:
                raise ValueError("No small union for " + frame)
            wid, *expected = record
            w = papers[wid]
            prior = set(w["referenced_works"])
            year = w["publication_year"]
            ids = sorted(short(r) for r in prior | {w["id"]})
            query = f"publication_year:{year+1}-2025,cites:" + "|".join(ids)
            rows = {}
            for p in (1, 2):
                response = page(query, "id,publication_year,referenced_works", page=p)
                rows.update({row["id"]: row for row in response["results"]})
                if len(rows) == response["meta"]["count"]:
                    break
            counts = Counter()
            for row in rows.values():
                links = set(row["referenced_works"])
                direct, overlap = w["id"] in links, bool(prior & links)
                if not (direct or overlap):
                    raise ValueError(f"Missing union link for {wid}")
                key = "j" if direct and overlap else "i" if direct else "k"
                counts[key] += 1
                if row["publication_year"] <= year + 5:
                    counts[key+"5"] += 1
            result = [counts[k] for k in ("i","j","k","i5","j5","k5")]
            if result != expected or len(rows) != response["meta"]["count"]:
                raise ValueError((wid, expected, result))
            print(frame, wid, len(rows), result, "matched", flush=True)


if __name__ == "__main__":
    audit(Path(sys.argv[1]))

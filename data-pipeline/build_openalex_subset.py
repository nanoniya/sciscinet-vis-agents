"""Collect the public data (cached), build a citation witness table and export both snapshots."""
from collect import corpus, focal, groups, neighborhoods, short, here, annual_union
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import argparse
from datetime import date
from statistics import median
import hashlib
import duckdb
import pandas as pd


def evidence(ws):
    """Count direct citers by ID. Recover the reference-only count by subtraction."""
    counts, annual, refs, edges = [], [], [], set()
    for batch in groups(ws):
        targets = {w["id"] for w in batch}
        direct = defaultdict(set)
        rows = neighborhoods(batch)
        for cid, item in rows.items():
            for target in targets.intersection(item["referenced_works"]):
                direct[target].add(cid)
        for w in batch:
            work, year = w["id"], w["publication_year"]
            wid, prior = short(work), set(w["referenced_works"])
            refs.extend((wid, short(r)) for r in prior)
            unions = annual_union(w)
            by_year = defaultdict(Counter)
            for cid in direct[work]:
                item = rows[cid]
                when = item["publication_year"]
                if when <= year:
                    continue
                shared = prior.intersection(item["referenced_works"])
                by_year[when]["j" if shared else "i"] += 1
                for target in shared | {work}:
                    edges.add((short(cid), short(target), when))
            full, first = Counter(), Counter()
            for when in range(year + 1, 2026):
                total, m = unions.get(when, 0), by_year[when]
                if m.total() > total:
                    raise ValueError(f"Direct exceeds union for {wid} in {when}")
                m["k"] = total - m.total()
                annual.append((wid, when - year, total))
                full.update(m)
                if when <= year + 5:
                    first.update(m)
            record = [wid]
            for m in (full, first):
                record.extend([m["i"],m["j"],m["k"],(m["i"]-m["j"])/m.total() if m.total() else None])
            counts.append([*record, w["frame"], len(prior)])
    yield "forward_edges","source target citing_year", sorted(edges)
    yield "disruption","work_id n_i n_j n_k cd n_i5 n_j5 n_k5 cd5 sample_frame reference_count",counts
    yield "focal_references","work_id reference_id",sorted(refs)
    yield "citation_witnesses","work_id year_lag union_count",annual


def metadata(ws):
    index = {w["id"] for w in ws}
    authors, institutions, pairs = {}, {}, Counter()
    works, memberships, links = [], set(), set()
    for w in ws:
        wid = short(w["id"])
        topic = w["primary_topic"]
        team, fsu = set(), False
        for position, a in enumerate(w["authorships"]):
            aid = short(a["author"]["id"]) if a["author"]["id"] else f"{wid}-{position}"
            authors[aid] = a["author"]["display_name"]
            team.add(aid)
            for ins in a["institutions"] or [None]:
                iid = short(ins["id"]) if ins and ins["id"] else None
                if iid:
                    institutions[iid] = ins["display_name"]
                    fsu |= iid=="I103163165"
                memberships.add((wid, aid, iid))
        pairs.update(combinations(sorted(team),2))
        links.update((wid,short(r)) for r in w["referenced_works"] if r in index and r!=w["id"])
        works.append((wid,w["title"],w["publication_year"],len(w["authorships"]),w["cited_by_count"],
                     *(topic[level]["display_name"] for level in ["domain","field","subfield"]),
                     topic["display_name"],fsu))
    yield "works","work_id title publication_year team_size cited_by_count domain field subfield primary_topic is_fsu",works
    yield "authors","author_id display_name",list(authors.items())
    yield "institutions","institution_id display_name",list(institutions.items())
    yield "authorships","work_id author_id institution_id",sorted(memberships,key=str)
    yield "coauthor_edges","source target weight",[(a,b,v) for (a,b),v in pairs.items()]
    yield "citation_edges","source target",sorted(links)


def build(dest):
    dest.mkdir(parents=True, exist_ok=True)
    ws = focal()
    assert len({w["id"] for w in ws})==720
    papers = corpus(ws)
    assert len(papers)==3000
    db=dest/"sciscinet_subset.duckdb"
    schema=[]
    with duckdb.connect(str(db)) as con:
        for name,cols,rows in [*metadata(papers),*evidence(ws)]:
            frame=pd.DataFrame(rows, columns=cols.split())
            print(name,len(rows))
            con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM frame")
            con.table(name).write_parquet(str(dest/f"{name}.parquet"),compression='zstd')
            schema.append(f"| `{name}` | {len(rows):,} | {cols.replace(' ', ', ')} |")
        total=con.execute("SELECT sum(union_count) FROM citation_witnesses").fetchone()[0]
        summary=con.execute("""SELECT count(cd),count(cd5),min(publication_year),max(publication_year),
            sum(is_fsu::int) FROM disruption JOIN works USING(work_id)""").fetchone()
        nfsu=con.execute("select count(*) from works where is_fsu").fetchone()[0]
        print(summary,nfsu)
    lengths = [len(set(w["referenced_works"])) for w in ws]
    card=f"""# OpenAlex Subset Data Card

Snapshot date: {date.today().isoformat()} (CC0 metadata from [OpenAlex](https://openalex.org/)).

This local DuckDB + Parquet snapshot backs both projects:
1. A {len(papers):,}-article exploration corpus for interactive network and trend analysis in Tidal.
2. Forward-citation counts through 2025 for a {len(ws)}-article focal cohort ({summary[2]}-{summary[3]}) used to compute `CD` and `CD5`.

## Sampling procedure

For the {len(ws)}-paper disruption cohort, we sampled 400 candidate journal articles ({summary[2]}-{summary[3]}) from each of six overlapping frames using OpenAlex sample seed `231` (FSU `I103163165`, Computer Science, Life, Social, Physical, and Health Sciences), keeping 120 papers per frame with 1-30 authors and 8-35 indexed references (median {median(lengths):g}, range {min(lengths)}-{max(lengths)}; {summary[4]} FSU-affiliated).

The {len(papers):,}-paper exploration corpus expands those {len(ws)} papers across 1995-2025 ({nfsu:,} FSU-affiliated) with additional FSU/CS samples and keyword searches (`"visualization"`, `"bibliometric"`).

## Disruption (`CD` and `CD5`) calculation

Annual union counts (`{total:,}` paper-focal memberships) are stored in `citation_witnesses`, and direct/co-citation edges in `forward_edges`. `CD = (i - j) / (i + j + k)` has {summary[0]} full-window and {summary[1]} five-year scores.

## Table schema

| Table | Rows | Columns |
|---|---:|---|
{chr(10).join(schema)}
"""
    (dest/"DATASET_CARD.md").write_text(card)
    (dest/"SHA256SUMS").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
        for p in sorted(dest.iterdir()) if p.suffix in (".duckdb",".parquet",".md")))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,default=here.parent/"data")
    build(parser.parse_args().output)

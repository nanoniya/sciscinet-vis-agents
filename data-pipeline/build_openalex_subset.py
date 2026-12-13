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
    card=f"""# Two views of the OpenAlex sample

The [OpenAlex](https://openalex.org/) snapshot (CC0, built {date.today().isoformat()}) supports
two questions. Which fields cite each other within a collection of articles? How do later
papers cite a focal article relative to its predecessors? The second question needs
evidence well beyond the articles shown in the workbench.

## How we selected the papers

For the disruption study we drew 400 candidates from each of six overlapping frames
using OpenAlex sample seed 231. In priority order these are Florida State University
(I103163165), Computer Science (field 17), Life Sciences, Social Sciences, Physical
Sciences and Health Sciences. Each article needed a title, a primary topic, 1–30 listed
authors and 8–35 distinct indexed references. We excluded direct self-links from a
paper to itself. We assigned duplicate IDs to the first
eligible frame. Within each frame we sorted by ID, shuffled with one Python random
stream (seed 231), and kept the first 120 papers. Selection uses neither citation totals nor CD.

The {len(ws)} focal papers appeared in {summary[2]}–{summary[3]}. They have a median of
{median(lengths):g} indexed references (range {min(lengths)}–{max(lengths)}). Of these papers, {summary[4]}
include an FSU affiliation. Frame labels describe selection, so a paper selected from
Computing can also belong to Physical Sciences. The sample gives the six sources
equal weight by construction. The restrictions on references and indexing can still
change measured disruption. The analysis covers articles only.

The exploration corpus expands this sample to {len(papers):,} articles from 1995–2025,
including {nfsu:,} with an FSU affiliation. Additional FSU and computing samples,
title searches for “visualization” and “bibliometric”, and papers citing those search
results supply more connected examples. The resulting graph illustrates the sample.
It cannot estimate growth in research output or institutional productivity.

## Counting later papers

For each focal article F with reference set R, we query the union of works citing F
or any member of R, grouped by publication year through 2025. Each work contributes
once per focal article, even if it cites several predecessors. The sum of
the annual bins must agree with the API's total for that union. We store these
{total:,} paper–focal memberships as annual totals in `citation_witnesses`, including
empty years. This avoids screening out articles with widely cited references.

We also retrieve the direct citers of F, paginate to the returned total, and compare
their reference IDs with R. A later paper citing F alone contributes to i, and one
also citing any R contributes to j. The remaining members of the union contribute
to k. We retain direct edges and co-citations with R in `forward_edges`. Individual
IDs for reference-only papers are absent. A recount can verify i and j from links
and k from annual totals. It cannot independently reconstruct the underlying
OpenAlex union without querying the provider again.

CD = (i − j) / (i + j + k). We exclude the publication year and count through 2025
or just the first five subsequent years (CD5). A zero denominator gives a missing
score. There are {summary[0]} full-window and {summary[1]} five-year scores. All
focal years allow five subsequent years of observation. Missing links, merged IDs
and the use of calendar years can affect this comparison.

## Reading the tables

IDs omit the OpenAlex URL prefix. `citation_edges` runs from citing to cited work
within the exploration corpus. Coauthor edges count shared works once per pair.
Author positions determine team size. A position can have multiple affiliation
rows. `cited_by_count` is a cumulative value at retrieval. It need not match the
later-year window. The SciSciNet analogues of Team_Size, Year and Disruption are
`team_size`, `publication_year` and `cd`.

| Table | Rows | Columns |
|---|---:|---|
{chr(10).join(schema)}

## Reuse

Use the frozen DuckDB file or the equivalent Parquet tables for replication. Check
the hashes from this directory with `shasum -a 256 -c SHA256SUMS`. To acquire a new
snapshot from the repository root with Python 3.12, install the packages in
`data-pipeline/requirements.txt` and run `python data-pipeline/build_openalex_subset.py --output fresh-data`.
The collector caches responses and stops when the public allowance runs low. Resume
with the same command after the quota resets. The frozen inputs combine cached
public metadata and new queries. A later download can yield different records.

To check the counting method on a fresh download, run
`python data-pipeline/spot_check.py fresh-data/sciscinet_subset.duckdb`.
This selects one small citation neighborhood per frame and enumerates its later papers
by ID for both windows. It requires API access and the matching candidate cache. The
check covers small unions only. The local study replay uses the frozen tables and
does not call OpenAlex.
"""
    (dest/"DATASET_CARD.md").write_text(card)
    (dest/"SHA256SUMS").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
        for p in sorted(dest.iterdir()) if p.suffix in (".duckdb",".parquet",".md")))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,default=here.parent/"data")
    build(parser.parse_args().output)

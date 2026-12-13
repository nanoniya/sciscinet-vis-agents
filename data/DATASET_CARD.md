# Two views of the OpenAlex sample

The [OpenAlex](https://openalex.org/) snapshot (CC0, built 2026-12-14) supports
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

The 720 focal papers appeared in 2000–2018. They have a median of
19 indexed references (range 8–35). Of these papers, 120
include an FSU affiliation. Frame labels describe selection, so a paper selected from
Computing can also belong to Physical Sciences. The sample gives the six sources
equal weight by construction. The restrictions on references and indexing can still
change measured disruption. The analysis covers articles only.

The exploration corpus expands this sample to 3,000 articles from 1995–2025,
including 1,000 with an FSU affiliation. Additional FSU and computing samples,
title searches for “visualization” and “bibliometric”, and papers citing those search
results supply more connected examples. The resulting graph illustrates the sample.
It cannot estimate growth in research output or institutional productivity.

## Counting later papers

For each focal article F with reference set R, we query the union of works citing F
or any member of R, grouped by publication year through 2025. Each work contributes
once per focal article, even if it cites several predecessors. The sum of
the annual bins must agree with the API's total for that union. We store these
8,228,545 paper–focal memberships as annual totals in `citation_witnesses`, including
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
score. There are 720 full-window and 720 five-year scores. All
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
| `works` | 3,000 | work_id, title, publication_year, team_size, cited_by_count, domain, field, subfield, primary_topic, is_fsu |
| `authors` | 11,037 | author_id, display_name |
| `institutions` | 3,014 | institution_id, display_name |
| `authorships` | 15,514 | work_id, author_id, institution_id |
| `coauthor_edges` | 30,962 | source, target, weight |
| `citation_edges` | 1,713 | source, target |
| `forward_edges` | 78,114 | source, target, citing_year |
| `disruption` | 720 | work_id, n_i, n_j, n_k, cd, n_i5, n_j5, n_k5, cd5, sample_frame, reference_count |
| `focal_references` | 13,933 | work_id, reference_id |
| `citation_witnesses` | 10,371 | work_id, year_lag, union_count |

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

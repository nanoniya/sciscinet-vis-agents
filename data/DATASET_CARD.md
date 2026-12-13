# OpenAlex Subset Data Card

Snapshot date: 2026-12-14 (CC0 metadata from [OpenAlex](https://openalex.org/)).

This local DuckDB + Parquet snapshot backs both projects:
1. A 3,000-article exploration corpus for interactive network and trend analysis in Tidal.
2. Forward-citation counts through 2025 for a 720-article focal cohort (2000-2018) used to compute `CD` and `CD5`.

## Sampling procedure

For the 720-paper disruption cohort, we sampled 400 candidate journal articles (2000-2018) from each of six overlapping frames using OpenAlex sample seed `231`:
1. Florida State University (`I103163165`)
2. Computer Science (field `17`)
3. Life Sciences
4. Social Sciences
5. Physical Sciences
6. Health Sciences

Eligible focal papers required a non-empty title, primary topic, 1-30 listed authors, and 8-35 distinct indexed references (excluding self-links). Duplicate work IDs across frames were assigned to the first matching frame in the order above, sorted by ID, shuffled with Python RNG seed `231`, and truncated to 120 papers per frame (`6 x 120 = 720` total). Neither forward citation counts nor `CD` were used during selection.

The 720 focal papers span 2000-2018 with a median of 19 indexed references (range 8-35), including 120 FSU-affiliated papers. Frame labels reflect how a row entered the sample rather than mutually exclusive fields.

The 3,000-paper exploration corpus starts from those 720 focal papers and adds additional FSU and Computer Science samples, title searches for `"visualization"` and `"bibliometric"`, and papers citing those search hits across 1995-2025 (1,000 FSU-affiliated works in total). Because connected works were added intentionally, raw annual counts in `works` should not be used to estimate overall publication growth.

## Disruption (`CD` and `CD5`) calculation

For each focal work `F` with indexed reference set `R`:
- We query OpenAlex for the union of works citing `F` or any member of `R`, grouped by publication year through 2025. Each citing paper counts once per focal paper even if it cites multiple references in `R`. These annual union totals (`8,228,545` paper-focal memberships overall, including zero-count years) are stored in `citation_witnesses`.
- We also paginate all direct citers of `F` and compare their reference lists against `R`. Later papers citing `F` alone count toward `i`; papers citing both `F` and at least one work in `R` count toward `j`; the remaining union count gives `k`. Direct forward links and co-citation links with `R` are stored in `forward_edges` (individual IDs of `k`-only papers are not stored locally).

`CD = (i - j) / (i + j + k)`, excluding citations in the focal publication year itself. `CD` counts forward citations through 2025, and `CD5` restricts to the first five calendar years after publication. Zero denominators map to missing values; all 720 focal articles have defined `CD` and `CD5` scores.

## Table schema

Work, author, and institution IDs strip the `https://openalex.org/` prefix. `citation_edges` stores directed citing-to-cited edges within the 3,000-paper corpus. `coauthor_edges` counts shared papers per author pair. `team_size` equals the number of authorship positions on the work.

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

## Verification and rebuild

Verify checksums from `data/`:

```sh
shasum -a 256 -c SHA256SUMS
```

To pull a fresh snapshot from OpenAlex (Python 3.12, `pip install -r data-pipeline/requirements.txt`):

```sh
python data-pipeline/build_openalex_subset.py --output fresh-data
```

Responses are cached under `data-pipeline/cache/` so interrupted runs can resume after daily rate limits reset. `python data-pipeline/spot_check.py fresh-data/sciscinet_subset.duckdb` cross-checks union counts by enumerating individual paper IDs on small citation neighborhoods.

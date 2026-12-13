import os

for name in list(os.environ):
    if name.endswith(("_API_KEY", "_AUTH_TOKEN", "_BASE_URL")):
        os.environ.pop(name, None)

import duckdb
import pytest


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "fixture.duckdb"
    with duckdb.connect(str(path)) as con:
        con.execute("""
            CREATE TABLE works AS SELECT * FROM (VALUES
                ('a', 2018, 4, 'A', 'F', 'P'),
                ('b', 2022, 2, 'A', 'G', NULL)
            ) AS t(work_id, publication_year, team_size, domain, field, primary_topic);
            CREATE TABLE authorships AS SELECT 'a' AS work_id, '123' AS author_id;
            CREATE TABLE citation_edges AS SELECT 'b' AS source, 'a' AS target;
            CREATE TABLE "odd table" ("quote""name" DOUBLE);
        """)
    return path

import pytest

from app.harness import sandbox


def test_worker_refuses_missing_database(tmp_path):
    with pytest.raises(sandbox.IsolationError):
        sandbox.execute(tmp_path / "missing.duckdb", "raise AssertionError()")


@pytest.mark.native
def test_read_only_computation_and_isolation(database, tmp_path):
    sentinel = tmp_path / "sentinel"
    sentinel.write_text("private fixture")
    program = """
import os, socket
denied = []
def check(name, operation):
    try:
        operation()
    except (OSError, duckdb.Error):
        denied.append(name)

def connect():
    with socket.socket() as sock:
        sock.connect(("127.0.0.1", 1))

check("read", lambda: open(previous).read())
check("write", lambda: open(previous, "w"))
check("list", lambda: os.listdir("/"))
check("socket", connect)
check("process", lambda: os.posix_spawn("/usr/bin/true", ["true"], {}))
check("change", lambda: con.execute("DELETE FROM works"))
check("external", lambda: con.execute("SELECT * FROM read_text(?)", [previous]))
df = con.execute("SELECT team_size FROM works ORDER BY 1").df()
graph = nx.Graph()
graph.add_edge(1, 2)
data = dict(denied=denied, sizes=df.team_size.tolist(), vertices=len(graph),
            mean=float(scipy.stats.tmean(df.team_size)), keys=[k for k in os.environ if 'KEY' in k])
"""
    assert sandbox.execute(database, program, str(sentinel)) == {
        "denied": ["read", "write", "list", "socket", "process", "change", "external"],
        "sizes": [2, 4], "vertices": 2, "mean": 3, "keys": [],
    }
    assert sentinel.read_text() == "private fixture"


@pytest.mark.native
@pytest.mark.parametrize(("source", "expected"), [
    ("data=[1/0]", "ZeroDivisionError"),
    ("data=[float('nan')]", "JSON"),
    ("data=[]", "nonempty"),
    ("data=['x' * 7000000]", "exceeds"),
    ("while True: pass", "timed out"),
])
def test_worker_limits(database, source, expected):
    with pytest.raises(sandbox.AnalysisError, match=expected):
        sandbox.execute(database, source, timeout=1.5)

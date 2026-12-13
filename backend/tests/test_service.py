import json

import pytest
from fastapi.testclient import TestClient

from app import main
from app.agents import vis_synthesizer
from app.agents.profiler import profile_data
from app.harness import sandbox
from app.harness.vis_verifier import VerificationError, runtime_html


class ScriptedProvider:
    def __init__(self):
        self.calls = []
        self.answers = []

    def generate(self, prompt, schema):
        self.calls.append((prompt, schema))
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) == set(schema["properties"])
        return self.answers.pop(0)


@pytest.fixture
def service(database, tmp_path, monkeypatch):
    provider = ScriptedProvider()
    monkeypatch.setattr(main, "get_provider", lambda: provider)
    monkeypatch.setattr(main, "DATABASE", database)
    monkeypatch.setattr(main, "RUNS", tmp_path / "runs")
    with TestClient(main.app) as client:
        yield client, provider


def events(client, **body):
    response = client.post("/api/query", json=body)
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.text.endswith("\n\n")
    frames = response.text.strip().split("\n\n")
    assert all(f.startswith("data: ") and "\n" not in f for f in frames)
    items = [json.loads(f[6:]) for f in frames]
    assert len({i["run_id"] for i in items}) == 1
    return items


PLAN = {"objective": "Inspect teams", "extraction": "Read team_size", "topology": "Records",
        "layout": "Respect ordering", "interactions": "Expose labels", "reuse_data": False}


def test_profile_and_missing_data(service, monkeypatch, tmp_path):
    client, _ = service
    metadata = client.get("/api/profile").json()
    works = metadata["tables"]["works"]
    assert works["rows"] == 2
    assert works["columns"]["work_id"]["unique"]
    assert works["columns"]["publication_year"]["min"] == 2018
    assert works["columns"]["team_size"]["max"] == 4
    assert works["columns"]["domain"]["distinct"] == 1
    assert works["columns"]["primary_topic"]["nulls"] == 1
    assert metadata["tables"]["odd table"]["rows"] == 0
    assert set(metadata["join_keys"]["work_id"]) == {"works", "authorships"}
    assert metadata["edges"]["citation_edges"]["directed"]
    assert metadata["works_hierarchy"] == ["domain", "field", "primary_topic"]
    monkeypatch.setattr(main, "DATABASE", tmp_path / "missing")
    assert client.get("/api/profile").status_code == 503
    assert events(client, query="Check data")[-1]["stage"] == "error"
    assert not main.DATABASE.exists()


def test_api_validation(service):
    client, provider = service
    for body in ({"query": " "}, {"query": "q", "parent_id": "../file"}, {"query": "x"*8001}):
        assert client.post("/api/query", json=body).status_code == 422
    assert client.get("/api/runs/invalid").status_code == 404
    assert events(client, query="q", parent_id="0"*32)[-1]["stage"] == "error"
    assert not provider.calls


def test_runtime_uses_local_assets(service):
    client, _ = service
    response = client.get("/api/runtime")
    assert response.text == runtime_html()
    assert "/*__D3__*/" not in response.text and "/*__SANKEY__*/" not in response.text
    assert "sankey" in response.text and "<script src=" not in response.text
    assert "sandbox allow-scripts" in response.headers["content-security-policy"]


def test_repair_persistence_and_follow_up(service, monkeypatch):
    client, provider = service
    provider.answers = [PLAN, {"python": "bad"}, {"python": "fixed\n# test"},
                        {"javascript": "bad"}, {"javascript": "first"}]

    def execute(path, source, previous):
        if source == "bad":
            raise sandbox.AnalysisError("Invalid column\nline two")
        assert previous is None
        return [{"size": 4}, {"size": 2}]

    def verify(source, data):
        if source == "bad":
            raise VerificationError("Invalid geometry")
        assert data[0]["size"] == 4
        return "checked"

    monkeypatch.setattr(sandbox, "execute", execute)
    monkeypatch.setattr(vis_synthesizer, "verify", verify)
    trace = events(client, query="Inspect teams")
    assert trace[-1]["stage"] == "done"
    assert {i["stage"] for i in trace} == {
        "profiler", "planner", "data", "visualization", "verification", "done"}
    assert "Invalid column" in provider.calls[2][0]
    assert "Invalid geometry" in provider.calls[4][0]
    rid = trace[0]["run_id"]
    bundle = client.get("/api/runs/" + rid).json()
    assert bundle["trace"] == trace
    assert bundle["profile"]["shape"]["ranges"]["size"] == [2, 4]
    assert bundle["javascript"] == "first"
    assert (main.RUNS / rid / "data_profile.json").is_file()
    provider.answers = [dict(PLAN, reuse_data=True), {"javascript": "second"}]
    monkeypatch.setattr(sandbox, "execute", lambda *_: pytest.fail("Unexpected extraction"))
    follow = events(client, parent_id=rid, query="Use the same data with revised labels")
    assert follow[-1]["stage"] == "done"
    assert "Inspect teams" in provider.calls[-2][0] and "first" in provider.calls[-1][0]
    next_id = follow[0]["run_id"]
    assert next_id != rid
    new = client.get("/api/runs/" + next_id).json()
    assert new["data"] == bundle["data"] and new["python"] == bundle["python"]
    assert new["javascript"] == "second"
    assert client.get("/api/runs/" + rid).json() == bundle


@pytest.mark.parametrize("stage", ["data", "verification"])
def test_retry_bound_and_no_unverified_artifacts(stage, service, monkeypatch):
    client, provider = service

    def fail(*args):
        if stage == "data":
            raise sandbox.AnalysisError("failure")
        raise VerificationError("failure")

    provider.answers = [PLAN]
    if stage == "data":
        provider.answers.extend([{"python": "invalid"}] * 4)
        monkeypatch.setattr(sandbox, "execute", fail)
    else:
        provider.answers.extend([{"python": "ok"}] + [{"javascript": "invalid"}] * 4)
        monkeypatch.setattr(sandbox, "execute", lambda *_: [1])
        monkeypatch.setattr(vis_synthesizer, "verify", fail)
    trace = events(client, query="check")
    assert sum("failed." in item["message"] for item in trace) == 4
    assert not provider.answers and trace[-1]["stage"] == "error"
    assert client.get("/api/runs/" + trace[0]["run_id"]).status_code == 404
    assert not main.RUNS.exists()


def test_isolation_failure_never_retried(service, monkeypatch):
    client, provider = service
    provider.answers = [PLAN, {"python": "fixture"}]

    def fail(*args):
        raise sandbox.IsolationError("no kernel support")

    monkeypatch.setattr(sandbox, "execute", fail)
    trace = events(client, query="check")
    assert trace[-1]["stage"] == "error" and "isolation" in trace[-1]["message"]
    assert len(provider.calls) == 2


def test_profile_nested():
    result = profile_data({"rows": [{"k": None}, {"k": 4}], "empty": []})["shape"]
    assert result["rows"]["ranges"] == {"k": [4, 4]}
    assert result["empty"]["length"] == 0


def test_gallery_is_metadata_only(service, monkeypatch, tmp_path):
    client, provider = service
    public = tmp_path / "examples"
    monkeypatch.setattr(main, "EXAMPLES", public)
    key = "f" * 32
    for base, ident in [(public, key), (public, "invalid"), (main.RUNS, "b" * 32)]:
        folder = base / ident
        folder.mkdir(parents=True)
        for file in ("data.json", "data_profile.json"):
            (folder / file).write_text("{}")
        (folder / "run.json").write_text(json.dumps({
            "run_id": ident, "query": "Example query", "trace": [{"stage": "done"}],
            "python": "example source", "javascript": "chart source"}))
    assert client.get("/api/examples").json() == [
        {"run_id": key, "parent_id": None, "title": "Example query",
         "preview": False, "order": 0, "query": "Example query"}]
    assert client.get(f"/api/examples/{key}/preview").status_code == 404
    assert not provider.calls
    assert events(client, query="Example query")[-1]["stage"] == "error"
    assert len(provider.calls) == 1

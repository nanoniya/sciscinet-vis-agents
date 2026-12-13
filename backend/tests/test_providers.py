"""Check provider boundaries with local sentinels. No network or real credentials."""
import json
import subprocess
from pathlib import Path
import pytest
from app.harness import provider as p

SCHEMA = {"type":"object","properties":{"status":{"type":"string"}},
          "required":["status"],"additionalProperties":False}

@pytest.mark.parametrize("kind", ["codex", "claude"])
def test_cli_isolation(kind, monkeypatch):
    keys = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "COMPATIBLE_KEY")
    for key in keys:
        monkeypatch.setenv(key, "sentinel")
    monkeypatch.setenv("WHALES_PROVIDER",kind)
    def invoke(argv, **kw):
        assert all(k not in kw["env"] for k in keys)
        assert "sentinel" not in kw["input"] and "sentinel" not in str(argv)
        if kind=="codex":
            assert "--ephemeral" in argv and "read-only" in argv
            assert json.loads(Path(argv[argv.index("--output-schema")+1]).read_text())==SCHEMA
            Path(argv[argv.index("--output-last-message")+1]).write_text('{"status":"ok"}')
        else:
            assert "-p" in argv and "--tools" in argv
        return subprocess.CompletedProcess(argv,0,'{"structured_output":{"status":"ok"}}')
    monkeypatch.setattr(p.subprocess,"run",invoke)
    assert p.get_provider().generate("health check",SCHEMA)=={"status":"ok"}

def test_dotenv_only(monkeypatch,tmp_path):
    monkeypatch.setenv("COMPATIBLE_KEY","ambient")
    monkeypatch.setenv("OPENAI_API_KEY","ambient")
    config=tmp_path/".env"
    config.write_text("COMPATIBLE_BASE_URL=https://example.invalid/v1\nCOMPATIBLE_MODEL=component\n")
    with pytest.raises(ValueError):
        p.OpenAICompatibleEnvProvider(config)
    with config.open("a") as stream:
        stream.write("COMPATIBLE_KEY=local-fixture\n")
    assert p.OpenAICompatibleEnvProvider(config)._token=="local-fixture"

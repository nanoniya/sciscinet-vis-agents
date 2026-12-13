"""Exercise the parent pipe protocol with fixed responders that never execute input."""
import pytest

from app.harness import sandbox


@pytest.fixture
def responder(tmp_path, monkeypatch):
    worker = tmp_path / "responder.py"
    worker.write_text("""
import json, sys, time
if sys.argv[1].endswith('refuse'):
    print('refused', file=sys.stderr)
    sys.exit(1)
print('isolated', flush=True)
payload = json.load(sys.stdin)
mode = payload['previous']
if mode == 'wait':
    time.sleep(15)
elif mode == 'stderr':
    sys.stderr.write('x' * 800000)
elif mode == 'stdout':
    sys.stdout.write('x' * 8000000)
elif mode == 'invalid':
    print('[1e999]')
elif mode == 'error':
    print('fixture error', file=sys.stderr)
    sys.exit(1)
else:
    print(json.dumps({'received': payload}))
""")
    monkeypatch.setattr(sandbox, "WORKER", worker)
    return tmp_path


def test_handshake_and_request_round_trip(responder):
    with pytest.raises(sandbox.IsolationError, match="refused"):
        sandbox.execute(responder / "refuse", "fixture")
    assert sandbox.execute(responder, "fixture", [123]) == {
        "received": {"python": "fixture", "previous": [123]}}


@pytest.mark.parametrize(("mode", "message"), [
    ("stdout", "exceeds"), ("stderr", "exceeds"), ("wait", "timed out"),
    ("invalid", "finite"), ("error", "fixture error"),
])
def test_protocol_failure(responder, mode, message):
    with pytest.raises(sandbox.AnalysisError, match=message):
        sandbox.execute(responder, "fixture", mode, timeout=.4 if mode == "wait" else 4)

import json
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[2] / "tools"


def snapshot():
    return dict(
        documents={
            "src/x.py": ["invoke(doWork)", "result", "tail"],
            "lib/x.py": ["def doWork():", "    pass"],
            "lib/z.ts": [
                "export const unused = 3",
                "export function handleChange() {}",
            ],
            "other.ts": ["const result = 2", "const invoke = 3"],
        },
        spans=[["src/x.py", 0, 1]],
        log='File "src/x.py", line 2\nz.ts:2:4 handleChange',
    )


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(TOOLS))
    import context_request

    return context_request


@pytest.mark.parametrize(
    "request_data,code",
    [
        (dict(fact="location", path="src/x.py"), "verified"),
        (dict(fact="contract", path="x.py"), "ambiguous"),
        (dict(fact="location", path="src/x.py", line=2), "verified"),
        (dict(fact="location", path="lib/x.py"), "unseen"),
        (dict(fact="location", path="src/x.py", line=3), "unseen"),
        (dict(fact="continuation", path="src/x.py", line=1), "verified"),
        (dict(fact="continuation", path="src/x.py"), "invalid"),
        (dict(fact="location", path="z.ts", line=2), "verified"),
        (dict(fact="definition", symbol="doWork"), "verified"),
        (dict(fact="writer", symbol="handleChange"), "verified"),
        (dict(fact="caller", symbol="doWork"), "verified"),
        (dict(fact="definition", symbol="unused"), "unseen"),
        (dict(fact="definition", symbol="doW"), "unseen"),
        (dict(fact="definition", symbol="doWork", path="src/x.py"), "invalid"),
        (dict(fact="definition", symbol="doWork", reference="hidden"), "invalid"),
        (dict(fact="location", path="hidden/tests.py"), "unseen"),
        (dict(fact="location", path="src/x.py", line=True), "invalid"),
        (dict(fact="location", path="src/x.py", line=4), "invalid"),
        (dict(fact="location", path="src/x.py", line=0), "invalid"),
        (dict(fact="location", path="src/x.py", line=None), "invalid"),
        (dict(fact="unknown", path="src/x.py"), "invalid"),
        (None, "invalid"),
    ],
)
def test_validation(api, request_data, code):
    result = api.View(**snapshot()).check(request_data)
    assert result.code == code
    if code != "verified":
        assert result.path is result.line is result.symbol is None


@pytest.mark.parametrize(
    "path",
    [
        "/src/x.py",
        "../src/x.py",
        "src/../x.py",
        "C:/src/x.py",
        "src\\x.py",
        "src//x.py",
        "./src/x.py",
        "src/x.py\x00",
        "src/x.py:1",
    ],
)
def test_no_paths_from_user(api, path):
    assert (
        api.View(**snapshot()).check(dict(fact="location", path=path)).code == "invalid"
    )


def test_ambiguous_and_unresolved(api):
    data = snapshot()
    data["documents"]["b.ts"] = ["export function doWork() {}"]
    data["log"] = "unknownName\nx.py:1\n../lib/z.ts:1"
    view = api.View(**data)
    assert view.check(dict(fact="definition", symbol="doWork")).code == "ambiguous"
    assert (
        view.check(dict(fact="definition", symbol="unknownName")).code == "unresolved"
    )
    assert view.check(dict(fact="location", path="lib/x.py")).code == "unseen"
    assert view.check(dict(fact="location", path="lib/z.ts")).code == "unseen"


def test_frozen_and_legacy(api):
    data = snapshot()
    view = api.View(**data)
    data["documents"]["src/x.py"].append("late")
    assert view.check(dict(fact="location", path="src/x.py", line=4)).code == "invalid"
    assert (
        api.check_response(view, dict(status="empty", empty_reason="need_context")).code
        == "missing"
    )
    for reason in ["no_change", "unknown", "unsafe_edit"]:
        with pytest.raises(ValueError):
            api.check_response(view, dict(status="empty", empty_reason=reason))
    with pytest.raises(ValueError):
        api.View(**dict(data, spans=[["src/x.py", 0, 5]]))


def test_cli(api, tmp_path):
    a, b = tmp_path / "private", tmp_path / "secret"
    a.write_text(json.dumps(snapshot()))
    cmd = [sys.executable, str(TOOLS / "context_request.py"), str(a), str(b)]
    b.write_text(
        json.dumps(
            dict(
                status="empty",
                empty_reason="need_context",
                context_request=dict(fact="definition", symbol="doWork"),
            )
        )
    )
    ok = subprocess.run(cmd, capture_output=True, check=True)
    assert json.loads(ok.stdout) == dict(fact="definition", code="verified")
    assert not ok.stderr
    b.write_text('{"private":1,"private":2}')
    bad = subprocess.run(cmd, capture_output=True)
    assert bad.returncode == 2 and not bad.stdout and b"private" not in bad.stderr


def test_known_filename_does_not_expose_guessed_directory(api):
    view = api.View(**snapshot())
    assert view.check(dict(fact="location", path="lib/z.ts", line=2)).code == "unseen"


def test_trial_never_trusts_response_view(api):
    from trial_outcomes import trial

    view = api.View(**snapshot())
    row = dict(
        status="empty",
        empty_reason="need_context",
        ms=1,
        usage=dict(input=12, cached=2, output=1),
        view=snapshot(),
    )
    assert trial(row, {}, {})["request_missing"] == 1
    row["context_request"] = dict(fact="definition", symbol="doWork")
    assert trial(row, {}, {})["request_unchecked"] == 1
    stats = trial(row, {}, {}, view=view)
    assert stats["request_verified"] == 1 and stats["tests_not_run"] == 1
    assert "doWork" not in json.dumps(stats)
    row["context_request"]["symbol"] = "unused"
    assert trial(row, {}, {}, view=view)["request_unseen"] == 1
    with pytest.raises(ValueError):
        trial(dict(row, empty_reason="no_change"), {}, {}, view=view)
    with pytest.raises(ValueError):
        api.check_response(view, dict(row, edits=[{}]))

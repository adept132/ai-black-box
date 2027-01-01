import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[2] / "tools"


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(TOOLS))
    import blind_context

    return blind_context


def snapshot():
    return dict(
        documents={"private.py": ["def process_items():"] + ["    count += 1"] * 1000},
        terms=["process", "items"],
    )


def pack(folder, task):
    data = gzip.compress(json.dumps(task).encode())
    (folder / "private.gz").write_bytes(data)
    manifest = folder / "manifest.json"
    manifest.write_text(json.dumps({"private": hashlib.sha256(data).hexdigest()}))
    return manifest


def test_caps_and_deterministic_prefix(api):
    row = api.compare(**snapshot())
    assert row == api.compare(**snapshot())
    assert row["A"]["chars"] <= 4000 and row["B"]["chars"] <= 6000
    assert 0 < row["C"]["chars"] - row["A"]["chars"] <= 2000
    assert row["decisions"][0]["code"] == "added"
    assert row["C"]["spans"][: len(row["A"]["spans"])] == row["A"]["spans"]
    for m in "ABC":
        coords = [(p, i) for p, a, b in row[m]["spans"] for i in range(a, b)]
        assert len(coords) == len(set(coords))


def test_no_hit_and_no_request(api):
    row = api.compare({"a.py": ["foo"]}, ["bar"])
    values = api.evaluate(row, [["a.py", 0, 1]])
    assert row["C"] == row["A"]
    assert values["extra"]["no_request"] == 1
    assert all(values[k]["miss"] == 1 for k in "ABC")


def test_hidden_declarations_cannot_select_request(api):
    def requests(second):
        docs = {"a.py": ["load_item()"], "b.py": [second]}
        spans = [["a.py", 0, 1]]
        return api.propose(api.SourceView(docs, spans, ""), spans, ["item"])

    assert (
        requests("def load_item():")
        == requests("nothing")
        == [dict(fact="definition", symbol="load_item")]
    )


def test_regions_read_once_and_insertion_anchor(api):
    a = dict(spans=[["a", 0, 2], ["a", 2, 3]], chars=20)
    c = dict(spans=a["spans"] + [["a", 4, 6]], chars=40)
    result = api.evaluate(
        dict(A=a, B=a, C=c, decisions=[dict(code="added")]), [["a", 1, 3], ["a", 4, 4]]
    )
    assert result["C"]["delivered_chars"] == 60 and result["A"]["delivered_chars"] == 20
    assert result["A"]["redundant"] == 1 and result["A"]["missed"] == 1
    assert result["C"]["regions"] == 2 and result["C"]["all_hit"]
    assert result["extra"]["improved"] and result["extra"]["redundant"] == 0


def test_lock_before_reference(api, tmp_path):
    manifest = pack(tmp_path, snapshot())
    out = tmp_path / "out"
    ref = tmp_path / "ref"
    pin = api.freeze(manifest, out)
    assert b"count +=" not in out.read_bytes()
    with pytest.raises(FileExistsError):
        api.freeze(manifest, out)
    with pytest.raises(ValueError):
        api.grade(out, "wrong", ref)
    ref.write_text(json.dumps({"private": [["private.py", 0, 1]]}))
    summary = api.grade(out, pin, ref)
    assert summary["tasks"] == 1 and "private" not in json.dumps(summary)
    out.write_bytes(out.read_bytes() + b" ")
    with pytest.raises(ValueError):
        api.grade(out, pin, ref)


@pytest.mark.parametrize("case", ["duplicate", "mismatch", "traversal", "target"])
def test_invalid_inputs(api, tmp_path, case):
    manifest = pack(tmp_path, snapshot())
    if case == "duplicate":
        manifest.write_text('{"x":"a","x":"b"}')
    if case == "mismatch":
        (tmp_path / "private.gz").write_bytes(b"changed")
    if case == "traversal":
        manifest.write_text('{"../x":"a"}')
    if case == "target":
        pack(tmp_path, dict(snapshot(), targets=[]))
    with pytest.raises(ValueError):
        api.retrieve(manifest)


def test_cli(api, tmp_path):
    cmd = [sys.executable, str(TOOLS / "blind_context.py")]
    manifest = pack(tmp_path, snapshot())
    out = tmp_path / "locked"
    ref = tmp_path / "ref"
    proc = subprocess.run(
        cmd + ["freeze", str(manifest), str(out)],
        check=True,
        capture_output=True,
        text=True,
    )
    ref.write_text(json.dumps({"private": [["private.py", 0, 1]]}))
    grade = cmd + ["grade", str(out), proc.stdout.strip(), str(ref)]
    result = subprocess.run(grade, capture_output=True, check=True)
    assert json.loads(result.stdout)["tasks"] == 1 and b"private" not in result.stdout
    ref.write_text('{"other":[]}')
    bad = subprocess.run(grade, capture_output=True)
    assert bad.returncode == 2 and not bad.stdout and b"private" not in bad.stderr

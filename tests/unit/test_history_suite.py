from pathlib import Path

import pytest


def test_history_suite(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import history_suite as h

    objects = tmp_path / "objects"
    objects.mkdir()
    jobs = []
    for i in range(50):
        key = h.digest(str(i).encode())
        (objects / key).write_bytes(str(i).encode())
        task = f"T{i:03}"
        src = f"src/{i}.py"
        test = f"tests/test_{i}.py"
        deps = {"requirements.txt": key}
        answer = dict(
            task=task,
            answer=f"{i + 1:040x}",
            tests=[test],
            changes={src: h.digest(f"s{i}".encode()), test: h.digest(f"t{i}".encode())},
        )
        data = h.encode(answer)
        (tmp_path / (task + ".json")).write_bytes(data)
        jobs.append(
            dict(
                task=task,
                base=f"{i + 101:040x}",
                component="server",
                group="development" if i < 40 else "holdout",
                month="2025-01" if i < 40 else "2025-02",
                files={src: key, **deps},
                profile=h.digest(h.encode(deps)),
                grader_hash=h.digest(data),
                deps=deps,
                prompt=f"Fix display {i}",
            )
        )

    def verify():
        raw = h.encode(
            dict(
                protocol=1,
                network=False,
                minutes=30,
                runtime="test",
                runtime_manifest="test",
                jobs=jobs,
            )
        )
        (tmp_path / "suite.json").write_bytes(raw)
        return h.verify(tmp_path, tmp_path, h.digest(raw))

    assert verify()["holdout"] == 10
    for key, value in [
        ("prompt", jobs[0]["prompt"]),
        ("month", "2024-01"),
        ("profile", "bad"),
        ("grader_hash", "bad"),
        ("base", answer["answer"]),
        ("files", {**jobs[-1]["files"], "../bad": deps["requirements.txt"]}),
        ("files", {**jobs[-1]["files"], "leak": answer["changes"][src]}),
    ]:
        original = jobs[-1][key]
        jobs[-1][key] = value
        with pytest.raises(ValueError):
            verify()
        jobs[-1][key] = original
    (objects / deps["requirements.txt"]).write_bytes(b"modified")
    with pytest.raises(ValueError):
        verify()

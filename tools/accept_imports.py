"""Offline, synthetic release acceptance. Repeat both languages for every profile."""

import argparse
import json
import runpy
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from ai_black_box.adapters import SOURCES, summarize
from ai_black_box.import_profiles import catalog
from ai_black_box.usage_import import diagnostic, render


def accept(folder, exe=None):
    audit = runpy.run_path(str(Path(__file__).with_name("audit_import_080.py")))
    cases = audit["samples"]()
    assert set(cases) == set(SOURCES)
    marker = audit["CANARY"]
    reports = 0
    for lang, label in (
        ("en", "Experimental profile"),
        ("ru", "Экспериментальный профиль"),
    ):
        listing = catalog(lang)
        assert len(listing["profiles"]) == len(cases)
        assert {p["source"] for p in listing["profiles"]} == set(cases)
        if exe:
            out = subprocess.check_output(
                [exe, "import-profiles", "--lang", lang], timeout=30
            )
            assert json.loads(out) == listing
        for profile in listing["profiles"]:
            key = profile["source"]
            sample = cases[key]
            if key == "cursor":
                body = sample.replace("2026-01-01", marker)
            else:
                body = json.dumps(dict(sample, extra=marker + "</script>"))
            src = folder / (marker + (".csv" if key == "cursor" else ".json"))
            src.write_bytes(body.encode())
            data = summarize(key, [src])
            assert data["status"] == "ok" and data["coverage"]["valid"] == 1, key
            assert tuple(data["totals"][k] for k in audit["FIELDS"]) == audit[
                "expected"
            ](key), key
            assert all(profile[k] == v for k, v in data["verification"].items())
            html = render(data, lang)
            stderr = diagnostic(data, lang)
            assert label in html and label in stderr
            assert marker not in html + stderr + json.dumps(data)
            if exe:
                dest = folder.parent / f"{key}-{lang}.html"
                result = subprocess.run(
                    [
                        exe,
                        "import-usage",
                        "--source",
                        key,
                        "--input",
                        src,
                        "--lang",
                        lang,
                        "--out",
                        dest,
                    ],
                    check=True,
                    capture_output=True,
                    timeout=60,
                )
                assert json.loads(result.stdout) == data, key
                assert result.stderr.decode().splitlines() == stderr.splitlines(), key
                assert dest.read_text("utf8") == html, key
            assert src.read_bytes() == body.encode()
            reports += 1
    return {
        "profiles": len(cases),
        "localized_reports": reports,
        "exe": bool(exe),
        "reference": "synthetic",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp) / "input"
        folder.mkdir()
        print(json.dumps(accept(folder, args.exe)))

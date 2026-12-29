import json
import runpy
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box.adapters import SOURCES
from ai_black_box.cli import main
from ai_black_box.import_profiles import catalog


@pytest.mark.parametrize("source", SOURCES)
def test_profile(source, capsys):
    for lang in ("ru", "en"):
        assert main(["import-profiles", "--source", source, "--lang", lang]) == 0
        result = json.loads(capsys.readouterr().out)
        (only,) = result["profiles"]
        assert only["source"] == source and only["level"] == "experimental"
        assert only["producer_version"] is None and only["evidence"] == "synthetic"
        assert only["shape"] and only["limitation"]


def test_catalog_documented():
    text = (Path(__file__).resolve().parents[2] / "docs/versions/v0.8.7.md").read_text(
        "utf8"
    )
    for lang in ("ru", "en"):
        profiles = catalog(lang)["profiles"]
        assert len(profiles) == 24
        for profile in profiles:
            row = next(
                line
                for line in text.splitlines()
                if line.startswith("| " + profile["source"] + " |")
            )
            assert all(str(profile[k]) in row for k in ("shape", "limitation", "level"))


def test_acceptance():
    script = Path(__file__).resolve().parents[2] / "tools/accept_imports.py"
    with TemporaryDirectory() as tmp:
        data = runpy.run_path(str(script))["accept"](Path(tmp))
    assert data["localized_reports"] == 48

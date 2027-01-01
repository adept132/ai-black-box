"""Read-only compatibility snapshot for the 1.0 release candidates.

Use only the repository fixture. This tool does not inspect the user's sessions.
"""

import argparse
import json
from pathlib import Path

from ai_black_box.actions import RULES
from ai_black_box.analytics import Ledger
from ai_black_box.cli import build_parser
from ai_black_box.field_study import ACTIONS, COSTS, COUNTS, review
from ai_black_box.import_profiles import catalog
from ai_black_box.projects import SCOPE_VERSION

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "docs" / "contracts-1.0.json"


def commands(parser, name="ai-black-box"):
    # Ignore translated help and runtime version strings.
    flags = {}
    result = {
        name: dict(
            arguments=flags,
            exclusive=[
                [g.required, sorted(x.dest for x in g._group_actions)]
                for g in parser._mutually_exclusive_groups
            ],
        )
    }
    for arg in parser._actions:
        if isinstance(arg, argparse._SubParsersAction):
            flags[arg.dest] = ["subcommands", arg.required]
            for key, child in arg.choices.items():
                result.update(commands(child, name + " " + key))
        else:
            flags[" ".join(arg.option_strings) or arg.dest] = [
                type(arg).__name__,
                arg.dest,
                arg.required,
                arg.nargs,
                getattr(arg.type, "__name__", None),
                arg.default,
                list(arg.choices) if arg.choices is not None else None,
            ]
    return result


def snapshot():
    data = Ledger(
        [ROOT / "tests" / "fixtures"], 1767225600000, 1767229200000, "UTC"
    ).report(include_growth=True)
    profiles = catalog("en")
    row = dict.fromkeys(COSTS + COUNTS, 0)
    row.update(root=1, result="accepted")
    trial = review(
        [
            dict(
                project=1,
                action=ACTIONS[0],
                planned=1,
                budget=2,
                pairs=[dict(control=row, rule=row)],
            )
        ]
    )
    return dict(
        baseline="0.16.10",
        cli=commands(build_parser("ru")),
        scan=dict(
            versions={k: data[k] for k in data if k.endswith("_version")},
            fields=sorted(data),
            coverage=sorted(data["coverage"]),
            calls=list(data["calls"][0]),
            groups=sorted(data["groups"][0]),
            totals=data["totals"],
        ),
        csv=[
            ("timestamp_iso" if k == "timestamp_ms" else k)
            for k in data["calls"][0]
            if k not in ("growth", "pair")
        ],
        imports=dict(
            schema=profiles["schema"],
            sources=sorted(p["source"] for p in profiles["profiles"]),
        ),
        actions=sorted(RULES),
        scope_version=SCOPE_VERSION,
        study=dict(
            schema=trial["schema_version"],
            actions=list(ACTIONS),
            inputs=sorted(row),
            outputs=sorted(trial["projects"][0]["rule"]),
        ),
    )


def check():
    expected = json.loads(BASE.read_text(encoding="utf8"))
    actual = snapshot()
    changed = sorted(
        k for k in expected.keys() | actual.keys() if actual.get(k) != expected.get(k)
    )
    if changed:
        raise ValueError("Frozen contracts changed in " + ", ".join(changed))
    return actual


if __name__ == "__main__":
    result = check()
    print(
        json.dumps(
            dict(
                baseline=result["baseline"],
                commands=len(result["cli"]),
                profiles=len(result["imports"]["sources"]),
            )
        )
    )

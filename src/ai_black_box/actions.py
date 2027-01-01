"""Recommendation catalogue, local previews and bounded agent responses."""

import hashlib
import json
import os
import re
import secrets
import time
from pathlib import Path
from tempfile import NamedTemporaryFile

from platformdirs import user_data_path

from .advice import CONTEXT_KEY, card, context_evidence, translations
from .analytics import Ledger
from .projects import SCOPE_VERSION
from .scanner import linked, roots

RULES = {
    "trim-output": [
        "Фильтруйте длинные логи и сводите таблицы локально. Показывайте нужные строки с источниками. Расширяйте выборку для проверки.",
        "Доля крупных выводов среди сопоставимых вызовов",
    ],
    "handoff": [
        "Перед самостоятельным этапом подготовьте сводку цели, решений, проверок, файлов и следующего шага.",
        "Медиана U на задачу проекта",
    ],
    "checkpoints": [
        "После крупных этапов фиксируйте проверенные выводы и ссылки на подробные результаты.",
        "Вызовы B на 100 задач",
    ],
    "split-work": [
        "Проверьте пересечение заданий. При подтверждённом дублировании разделите области работы агентов.",
        "Медиана U задачи с потомками",
    ],
    "issue-draft": [
        "Сверьте соседние вызовы и подготовьте обезличенную карточку для обсуждения.",
        "Только диагностика",
    ],
}
WEEK = 604800000


def recommend(x):
    if "quick_zero" in x["flags"]:
        return "issue-draft"
    if "large_tool" in x["flags"]:
        return "trim-output"
    if x["class"] == "A":
        return "handoff"
    if x["class"] == "B":
        return "checkpoints"
    if x["class"] == "C":
        return "issue-draft"
    if x["child"]:
        return "split-work"
    return None


def digest(b):
    return hashlib.sha256(b).hexdigest()


def location(path):
    p = Path(path).absolute()
    if not p.is_dir() or any(linked(a) for a in [p, *p.parents]):
        raise ValueError
    project = next((a for a in [p, *p.parents] if (a / ".git").exists()), p).resolve()
    if project == Path.home() or project == project.parent:
        raise ValueError
    return project


def storage(project):
    return user_data_path("ai-black-box", appauthor=False) / digest(
        os.fsencode(os.path.normcase(project))
    )


def atomic(path, content):
    temp = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as f:
            temp = Path(f.name)
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def write(folder, data):
    folder.mkdir(parents=True, exist_ok=True)
    atomic(folder / (data["id"] + ".json"), json.dumps(data).encode())


def read(folder, key, prefix):
    if not re.fullmatch(prefix + r"[0-9a-f]{16}", key):
        return None
    p = folder / (key + ".json")
    if not p.is_file() or linked(p):
        return None
    r = json.loads(p.read_bytes())
    if not isinstance(r, dict):
        raise ValueError
    # Calendar summaries from before schema 1 are still readable. Mutating
    # commands require an explicit version before attempting recovery.
    if "schema" in r and (type(r["schema"]) is not int or r["schema"] != 1):
        raise ValueError
    if r["id"] != key or r["project"] != folder.name:
        return None
    return r


def source_key(paths, project_sessions=False):
    if project_sessions:
        return digest(("project-sessions-v1:" + source_key(paths)).encode())

    return digest(json.dumps([os.path.normcase(p.resolve()) for p in paths]).encode())


def snapshot(project):
    target = project / "AGENTS.md"
    if linked(target) or (
        target.exists() and (not target.is_file() or target.stat().st_nlink != 1)
    ):
        raise ValueError
    raw = target.read_bytes() if target.exists() else b""
    if b"\0" in raw:
        raise ValueError
    raw.decode("utf-8-sig")
    return target, raw, digest(raw) if target.exists() else None


def block(key, action, raw):
    eol = "\r\n" if b"\r\n" in raw else "\n"
    prefix = "" if not raw or raw.endswith(b"\n") else eol
    return prefix + eol.join(
        [
            f"<!-- AI Black Box {key} -->",
            RULES[action][0],
            f"<!-- /AI Black Box {key} -->",
            "",
        ]
    )


def has_override(project, where):
    here = Path(where).resolve()
    while here.is_relative_to(project):
        if (here / "AGENTS.override.md").exists() or (
            here != project and (here / "AGENTS.md").exists()
        ):
            return True
        if here == project:
            break
        here = here.parent
    return False


def applicable(rows, action):
    if action == "split-work":
        return any(x["child"] for x in rows)
    return any(recommend(x) == action for x in rows)


def preview(a, project, rows, now):
    action = a.key
    if action not in RULES or action == "issue-draft":
        return "unsupported_action", {}
    if not applicable(rows, action):
        return "not_applicable", {}
    if action == "split-work" and not a.confirm_overlap:
        return "confirm_overlap", {}
    manual = a.manual or action == "handoff"
    folder = storage(project)
    eid = "E" + secrets.token_hex(8)
    diff = None
    original = None
    if not manual:
        if has_override(project, a.project):
            return "conflict", {}
        _, raw, original = snapshot(project)
        if RULES[action][0].encode() in raw:
            return "already_present", {}
        diff = block(eid, action, raw)
    item = dict(
        id="P" + eid[1:],
        project=folder.name,
        action=action,
        manual=manual,
        expires=now + 1800000,
        original=original,
        template=digest(json.dumps(RULES[action]).encode()),
        schema=1,
        scope_version=SCOPE_VERSION,
    )
    item["source"] = source_key(roots(a), getattr(a, "project_sessions", False))
    write(folder, item)
    return "preview", dict(
        preview_id=item["id"],
        target="manual" if manual else "AGENTS.md",
        diff=diff,
        rule=RULES[action][0],
        metric=RULES[action][1],
        expires=item["expires"],
        days=7,
    )


def diagnose(rows):
    groups = {}
    for i, x in enumerate(rows):
        action = recommend(x)
        if not action:
            continue
        project = x["project_alias"]
        key = (project, action, x["log_alias"] if project == "P00" else "")
        item = groups.setdefault(key, dict(calls=0, uncached=0, peaks=[]))
        item["calls"] += 1
        item["uncached"] += x["uncached"]
        peaks = item["peaks"]
        peaks.append(i)
        peaks.sort(key=lambda j: -rows[j]["uncached"])
        del peaks[3:]

    found = []
    for project, action, log in sorted(
        groups, key=lambda k: (-groups[k]["uncached"], k)
    )[:3]:
        item = groups[project, action, log]
        i = item["peaks"][0]
        x = rows[i]
        around = [
            {
                k: y[k]
                for k in (
                    "input",
                    "cached",
                    "uncached",
                    "output",
                    "gap_ms",
                    "class",
                    "flags",
                )
            }
            for y in rows[max(i - 1, 0) : i + 2]
            if x["log_alias"] == y["log_alias"] and project == y["project_alias"]
        ]
        found.append(
            dict(
                action_id=action,
                neighbors=around,
                project=project,
                calls=item["calls"],
                uncached=item["uncached"],
                examples=[
                    dict(
                        log=rows[j]["log_alias"],
                        call_index=rows[j]["call_index"],
                        group=rows[j]["group_alias"],
                        uncached=rows[j]["uncached"],
                    )
                    for j in item["peaks"]
                ],
                group=x["group_alias"],
            )
        )
    return dict(
        findings=found, calls=len(rows), uncached=sum(x["uncached"] for x in rows)
    )


def run(a, version):
    def respond(status, data=None, coverage=None, code=0):
        if (
            data
            and a.command == "experiment"
            and a.operation == "plan"
            and "action" in data
        ):
            data["evidence"] = card(data["action"], a.lang)
        result = dict(
            version=version,
            status=status,
            data=data or {},
            coverage=coverage or {},
            warnings=["partial"] if code == 3 else [],
        )
        encoded = json.dumps(result, ensure_ascii=True)
        if len(encoded) > 8189:
            result.update(status="response_too_large", data={})
            encoded = json.dumps(result)
        print(encoded)
        return code

    if getattr(a, "key", None) == CONTEXT_KEY:
        if a.command == "action" and a.operation == "evidence":
            return respond("ok", dict(action=a.key, evidence=context_evidence(a.lang)))
        return respond("unsupported_action")
    if a.command == "action" and a.operation == "evidence":
        if a.key not in RULES:
            return respond("unsupported_action")
        return respond("ok", dict(action=a.key, evidence=card(a.key, a.lang)))
    now = int(time.time() * 1000)
    try:
        paths = roots(a)
        current = getattr(a, "current", False)
        if current:
            key = os.environ.get("CODEX_THREAD_ID", "")
            if not re.fullmatch("[A-Za-z0-9_-]{1,128}", key):
                return respond("scope_unknown")
            from collections import Counter

            from .scanner import discover

            paths = [p for p, _ in discover(paths, Counter()) if key in p.name]
            if not paths:
                return respond("scope_unknown")
            project = None
        else:
            project = location(a.project)
            state = storage(project)
            if (
                any(linked(p) for p in [state, *state.parents])
                or any(
                    project.is_relative_to(p.resolve())
                    or state.is_relative_to(p.resolve())
                    for p in paths
                )
                or state.is_relative_to(project)
            ):
                return respond("conflict")
        if (
            a.command not in ("diagnose", "action")
            or getattr(a, "operation", None) == "apply"
        ):
            from .experiments import execute

            return execute(a, project, paths, now, respond)
        from .project_sessions import scoped_ledger

        book = scoped_ledger(
            Ledger,
            paths,
            project,
            now - 30 * 86400000,
            now,
            getattr(a, "project_sessions", False),
        )
        scope = {key} if current else book.scope(project)
        if current and (key not in book.parents or key in book.ambiguous):
            return respond("scope_unknown")
        report = book.report(scope)
        rows = report["calls"]
        coverage = dict(
            book.c,
            selected_threads=len(scope),
            excluded_threads=len(book.parents) - len(scope),
            period=[book.start, book.end],
        )
        if book.code == 4:
            return respond("unreadable", coverage=coverage, code=4)
        if a.command == "diagnose":
            findings = diagnose(rows)
            keys = {x["action_id"] for x in findings["findings"]}
            keys.update(
                p["action"] for p in report["projects"][:3] if p["action"] in RULES
            )
            return respond(
                "ok" if rows else "empty",
                dict(
                    **findings,
                    evidence={k: card(k, compact=True) for k in sorted(keys)},
                    projects=[
                        {
                            k: p[k]
                            for k in ("alias", "profile", "calls", "uncached", "action")
                        }
                        for p in report["projects"][:3]
                    ],
                ),
                coverage,
                book.code,
            )
        if a.local_preview and a.json:
            return respond("incompatible_options", code=2)
        status, data = preview(a, project, rows, now)
        if status == "preview":
            data["evidence"] = card(a.key, a.lang)
        if a.local_preview and status == "preview":
            # Never include the local root in the agent protocol.
            root = str(project)
            en = a.lang == "en"

            def label(ru, english):
                return english if en else ru

            catalog = translations() if en else {}
            info = data["evidence"]
            print(
                label("Основание ·", "Evidence ·"),
                label(
                    "Пилот" if info["study"] else "Наблюдение",
                    "Pilot" if info["study"] else "Observation",
                ),
                label("· проектов", "· projects"),
                info["projects"],
                label("· экономия не подтверждена", "· savings unconfirmed"),
            )
            print(info["scope_limit"])
            for field in ("applies", "text", "quality", "tokens", "risk", "check"):
                print(info[field])
            print(
                label("Корень проекта ·", "Project root ·"),
                root if root.isprintable() else ascii(root),
            )
            print(
                label("Предпросмотр ·", "Preview ·"),
                data["preview_id"],
                label("· действует 30 минут", "· valid for 30 minutes"),
            )
            print(
                label("Метрика ·", "Metric ·"),
                catalog.get(data["metric"], data["metric"]),
                label("· срок 7 дней", "· 7 days"),
            )
            if book.code:
                print(
                    label("Внимание · неполное покрытие", "Warning · partial coverage")
                )
            if data["diff"] is None:
                print(
                    label(
                        "Ручное действие без изменения файлов",
                        "Manual action without file changes",
                    )
                )
                print(catalog.get(data["rule"], data["rule"]))
            else:
                print(
                    label(
                        "В конец AGENTS.md будет добавлен только этот блок",
                        "Only the following block in Russian will be appended to AGENTS.md",
                    )
                )
                print("-----")
                print(data["diff"].replace("\r\n", "\n"), end="")
                print("-----")
            print(
                label(
                    "Файлы проекта не изменены. Наблюдение не начато.",
                    "Project files are unchanged. No experiment has started.",
                )
            )
            return book.code
        return respond(status, data, coverage, book.code)
    except (OSError, ValueError, KeyError, OverflowError, TypeError, RuntimeError):
        return respond("conflict")


def register(commands):
    d = commands.add_parser("diagnose")
    area = d.add_mutually_exclusive_group(required=True)
    area.add_argument("--current", action="store_true")
    area.add_argument("--project")
    act = commands.add_parser("action").add_subparsers(dest="operation", required=True)
    evidence = act.add_parser("evidence")
    evidence.add_argument("key")
    evidence.add_argument("--json", action="store_true")
    prev = act.add_parser("preview")
    prev.add_argument("key")
    prev.add_argument("--project", required=True)
    prev.add_argument("--manual", action="store_true")
    prev.add_argument(
        "--local-preview",
        action="store_true",
        help="Show the private project root and exact proposed text in this terminal only",
    )
    prev.add_argument("--confirm-overlap", action="store_true")
    apply = act.add_parser("apply")
    experiments = commands.add_parser("experiment").add_subparsers(
        dest="operation", required=True
    )
    ops = [apply] + [
        experiments.add_parser(k) for k in ("plan", "start", "list", "check", "revert")
    ]
    for p in ops:
        p.add_argument("--project", required=True)
        if p.prog.split()[-1] != "list":
            p.add_argument("key")
        if p.prog.endswith("check"):
            mode = p.add_mutually_exclusive_group()
            mode.add_argument(
                "--read-only",
                action="store_true",
                help="Проверить без записи и восстановления состояния эксперимента"
                if p.language == "ru"
                else "Check without saving or recovering experiment state",
            )
            mode.add_argument(
                "--quality",
                choices=["unknown", "same", "better", "worse"],
                default=None,
            )
    for p in (prev, *ops):
        if p.prog.split()[-1] not in ("list", "revert"):
            p.add_argument(
                "--project-sessions",
                action="store_true",
                help="Select sessions started in the project and their descendants",
            )
    for p in (prev, d, *ops):
        p.add_argument("--json", action="store_true")
        p.add_argument("--input")
        p.add_argument("--home")

"""Command line entry point. Keep diagnostics independent of session discovery."""

import argparse
import json
import logging
import platform
import sys
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path

NAME = "ai-black-box"
VERSION = version(NAME)
logger = logging.getLogger(NAME)


HELP_RU = {
    "Audit numeric report totals and context growth": "Сверить итоги и рост контекста числового отчёта",
    "Select sessions started in the project and their descendants": "Выбрать начатые в проекте сеансы и их потомков",
    "Recalculate context growth from a numeric JSON report": "Пересчитать рост контекста из числового отчёта JSON",
    "Numeric JSON from scan --json": "Числовой отчёт scan --json",
    "Local diagnostics for Codex sessions.": "Локальная диагностика сеансов Codex.",
    "show this help message and exit": "Показать справку и выйти",
    "show program's version number and exit": "Показать версию и выйти",
    "Language for help and reports (default ru)": "Язык справки и отчётов (по умолчанию ru)",
    "Show runtime details without reading logs": "Проверить среду без чтения журналов",
    "Inspect a local snapshot": "Проанализировать локальные журналы",
    "Generate synthetic report": "Создать синтетический пример",
    "Show the private project root and exact proposed text in this terminal only": "Показать локальный путь и точный текст правки только в этом терминале",
    "Log progress to stderr": "Выводить ход работы в stderr",
    "Print machine-readable output": "Вывести данные в JSON",
    "Codex data root with sessions and archived_sessions": "Каталог Codex с sessions и archived_sessions",
    "One JSONL or JSONL.ZST file or a directory of session logs": "Файл JSONL или JSONL.ZST либо каталог журналов",
    "Last N days of 24 hours (default 30). Do not combine with --from or --to": "Последние N суток (по умолчанию 30). Не совмещать с --from или --to",
    "Inclusive ISO 8601 start with UTC offset, e.g. 2026-01-01T00:00:00Z": "Начало включительно в ISO 8601 со смещением UTC, например 2026-01-01T00:00:00Z",
    "Exclusive ISO 8601 end with UTC offset. Requires --from": "Конец интервала без включения границы. Требуется --from и смещение UTC",
    "Time zone for display and calendar days, e.g. UTC": "Часовой пояс отчёта и границ суток, например UTC",
    "Write numeric report to a separate JSON file": "Сохранить числовые данные в отдельном файле JSON",
    "Explicitly replace existing output files. Otherwise use a new filename": "Разрешить замену существующих файлов",
    "Private JSON or TXT mapping of aliases to partial identifiers. Do not share": "Личная карта псевдонимов в JSON или TXT. Не передавайте её другим",
    "Include local project names only in the private HTML": "Показать имена проектов только в личном HTML",
    "Local directory labels and profiles (JSON)": "Локальные названия и профили каталогов (JSON)",
    "Include the experiment calendar in HTML (synthetic in demo)": "Добавить календарь экспериментов в HTML (в демо — синтетические примеры)",
    "Compare tool requests and outputs locally across overlapping streams": "Локально сравнить обращения к инструментам и вывод в пересекающихся потоках",
    "Compare tool outputs locally and include experimental episode review in HTML": "Сравнить вывод инструментов локально и добавить экспериментальный разбор эпизодов в HTML",
    "Open the saved HTML in the default browser": "Открыть HTML в браузере по умолчанию",
    "HTML destination outside log directories. Default report.html or demo.html": "Путь вне каталогов журналов. По умолчанию report.html или demo.html",
}


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, language="ru", **kwargs):
        self.language = language
        if language == "ru" and kwargs.get("description"):
            kwargs["description"] = HELP_RU[kwargs["description"]]
        super().__init__(*args, allow_abbrev=False, **kwargs)
        self.add_argument(
            "--lang",
            choices=("ru", "en"),
            default=language,
            help="Language for help and reports (default ru)",
        )

    def add_argument(self, *args, **kwargs):
        if self.language == "ru" and kwargs.get("help"):
            kwargs["help"] = HELP_RU.get(kwargs["help"], kwargs["help"])
        return super().add_argument(*args, **kwargs)

    def add_subparsers(self, **kwargs):
        from functools import partial

        return super().add_subparsers(
            parser_class=partial(Parser, language=self.language), **kwargs
        )

    def localize(self, text):
        if self.language == "en":
            return text
        return (
            text.replace("usage: ", "Использование: ")
            .replace("options:", "Параметры:")
            .replace("positional arguments:", "Позиционные аргументы:")
        )

    def format_help(self):
        return self.localize(super().format_help())

    def format_usage(self):
        return self.localize(super().format_usage())

    def error(self, message: str) -> None:
        # argparse may include private paths and arbitrary user input in message.
        self.print_usage(sys.stderr)
        detail = (
            "invalid arguments. See --help."
            if self.language == "en"
            else "Неверные аргументы. См. --help."
        )
        self.exit(2, f"{self.prog}: {detail}\n")


def build_parser(language="ru") -> Parser:
    def label(message):
        return HELP_RU[message] if language == "ru" else message

    parser = Parser(
        language=language,
        prog=NAME,
        description="Local diagnostics for Codex sessions.",
    )
    parser.add_argument(
        "--version",
        action="version",
        help="show program's version number and exit",
        version=f"{NAME} {VERSION}",
    )
    parser.add_argument("--verbose", action="store_true", help="Log progress to stderr")
    commands = parser.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser(
        "doctor", help=label("Show runtime details without reading logs")
    )
    doctor.add_argument(
        "--json", action="store_true", help="Print machine-readable output"
    )
    study = commands.add_parser(
        "field-study",
        help="Review local project costs"
        if language == "en"
        else "Сравнить затраты по проектам",
    )
    mode = study.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--project",
        action="append",
        help="Repeat for each project"
        if language == "en"
        else "Укажите для каждого проекта",
    )
    mode.add_argument(
        "--review",
        help="Paired review JSON" if language == "en" else "JSON парных оценок",
    )
    study.add_argument(
        "--input", help="Session directory" if language == "en" else "Папка сеансов"
    )
    study.set_defaults(home=None)
    audit = commands.add_parser(
        "audit-metrics", help=label("Audit numeric report totals and context growth")
    )
    audit.add_argument("--input", required=True, help="Numeric JSON from scan --json")
    replay = commands.add_parser(
        "replay-growth",
        help=label("Recalculate context growth from a numeric JSON report"),
    )
    replay.add_argument("--input", required=True, help="Numeric JSON from scan --json")
    scan = commands.add_parser("scan", help=label("Inspect a local snapshot"))
    sources = scan.add_mutually_exclusive_group()
    sources.add_argument(
        "--home", help="Codex data root with sessions and archived_sessions"
    )
    sources.add_argument(
        "--input", help="One JSONL or JSONL.ZST file or a directory of session logs"
    )
    scan.add_argument(
        "--days",
        help="Last N days of 24 hours (default 30). Do not combine with --from or --to",
        type=int,
    )
    scan.add_argument(
        "--from",
        help="Inclusive ISO 8601 start with UTC offset, e.g. 2026-01-01T00:00:00Z",
        dest="start",
    )
    scan.add_argument(
        "--to", help="Exclusive ISO 8601 end with UTC offset. Requires --from"
    )
    scan.add_argument("--tz", help="Time zone for display and calendar days, e.g. UTC")
    scan.add_argument("--json", help="Write numeric report to a separate JSON file")
    scan.add_argument(
        "--force",
        help="Explicitly replace existing output files. Otherwise use a new filename",
        action="store_true",
    )
    scan.add_argument(
        "--local-map",
        help="Private JSON or TXT mapping of aliases to partial identifiers. Do not share",
    )
    scan.add_argument(
        "--local-names",
        action="store_true",
        help="Include local project names only in the private HTML",
    )
    scan.add_argument(
        "--project-config", help="Local directory labels and profiles (JSON)"
    )
    demo = commands.add_parser("demo", help=label("Generate synthetic report"))
    demo.add_argument(
        "--force",
        help="Explicitly replace existing output files. Otherwise use a new filename",
        action="store_true",
    )
    for cmd in (demo, scan):
        cmd.add_argument(
            "--include-experiments",
            action="store_true",
            help="Include the experiment calendar in HTML (synthetic in demo)",
        )
        cmd.add_argument(
            "--similarity",
            action="store_true",
            help="Compare tool requests and outputs locally across overlapping streams",
        )
        cmd.add_argument(
            "--episodes",
            action="store_true",
            help="Compare tool outputs locally and include experimental episode review in HTML",
        )
        cmd.add_argument(
            "--open",
            help="Open the saved HTML in the default browser",
            action="store_true",
        )
        cmd.add_argument(
            "--out",
            help="HTML destination outside log directories. Default report.html or demo.html",
        )
    from .actions import register

    register(commands)
    from . import usage_import

    usage_import.register(commands, language)
    return parser


class UnsafeOutput(ValueError):
    """The destination conflicts with input, configuration or another export."""


def validate_output(name, paths, force):
    import os

    from .scanner import linked

    out = Path(name)
    if (
        not out.name
        or out.name.lower() == "agents.md"
        or out.name.lower().endswith((".jsonl", ".jsonl.zst"))
        or linked(out)
        or any(
            out.resolve().is_relative_to(
                p.resolve().parent if p.is_file() else p.resolve()
            )
            for p in paths
        )
    ):
        raise UnsafeOutput
    if out.exists():
        if not out.is_file() or out.stat().st_nlink != 1:
            raise UnsafeOutput
        if not force:
            raise FileExistsError
        if not os.access(out, os.W_OK):
            raise PermissionError
    if not out.parent.is_dir() or not os.access(out.parent, os.W_OK):
        raise PermissionError
    return out


def destinations(args, paths):
    from .scanner import roots

    protected = paths + roots(argparse.Namespace(home=None, input=None))
    names = [args.out or ("demo.html" if args.command == "demo" else "report.html")]
    if args.command == "scan":
        if args.json is not None:
            names.append(args.json)
        if args.local_map is not None:
            if Path(args.local_map).suffix.lower() not in (".json", ".txt"):
                raise UnsafeOutput
            names.append(args.local_map)
    resolved = {Path(k).resolve() for k in names}
    if len(resolved) != len(names) or (
        getattr(args, "project_config", None)
        and Path(args.project_config).resolve() in resolved
    ):
        raise UnsafeOutput
    return [validate_output(name, protected, args.force) for name in names]


def entrypoint():
    # Windows pipes may use a legacy code page without Cyrillic support.
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    return main()


def main(argv: Sequence[str] | None = None) -> int:
    # Select the language before argparse handles --help or invalid arguments.
    tokens = list(sys.argv[1:] if argv is None else argv)
    language = "ru"
    for i, token in enumerate(tokens):
        if token == "--":
            break
        if token == "--lang" and i + 1 < len(tokens):
            language = tokens[i + 1]
        elif token.startswith("--lang="):
            language = token.partition("=")[2]
    args = build_parser("en" if language == "en" else "ru").parse_args(tokens)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s: %(message)s",
    )
    if args.command in ("demo", "scan"):
        return run_report(args)
    if args.command == "import-profiles":
        from .import_profiles import catalog

        result = catalog(args.lang)
        if args.source:
            result["profiles"] = [
                entry for entry in result["profiles"] if entry["source"] == args.source
            ]
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "import-usage":
        from .usage_import import run

        return run(args)
    if args.command == "field-study":
        from .field_study import run

        return run(args)
    if args.command == "audit-metrics":
        from .metric_audit import run

        return run(args.input, args.lang)
    if args.command == "replay-growth":
        from .replay import run

        return run(args.input, args.lang)
    if args.command != "doctor":
        from .actions import run

        return run(args, VERSION)
    return doctor(args)


def run_report(args):
    import webbrowser

    from . import projects
    from .actions import atomic
    from .analytics import Ledger
    from .report import demo_calendar, render, sample
    from .scanner import roots, window

    demo = args.command == "demo"
    paths = [] if demo else roots(args)
    config = {}
    if not demo:
        try:
            start, end, zone = window(args)
        except ValueError:
            print(
                (
                    "Invalid time range or time zone. Use --days N or --from and --to with UTC offsets. Check --tz."
                    if args.lang == "en"
                    else "Неверный период или часовой пояс. Укажите --days N или пару --from и --to с UTC-смещением. Проверьте --tz."
                ),
                file=sys.stderr,
            )
            return 2
        try:
            config = projects.local_config(args.project_config)
        except FileNotFoundError:
            print(
                (
                    "Configuration not found. Check --project-config or omit it."
                    if args.lang == "en"
                    else "Конфигурация не найдена. Проверьте --project-config или уберите этот параметр."
                ),
                file=sys.stderr,
            )
            return 5
        except (OSError, ValueError, TypeError, RuntimeError, RecursionError):
            print(
                (
                    "Cannot read configuration. Check permissions, JSON format and project profiles."
                    if args.lang == "en"
                    else "Не удалось прочитать конфигурацию. Проверьте доступ, формат JSON и профили проектов."
                ),
                file=sys.stderr,
            )
            return 5
    try:
        targets = destinations(args, paths)
        episode_keys = {} if args.episodes else None
        if demo:
            report = sample(
                similarity=args.similarity,
                episodes=args.episodes,
                episode_keys=episode_keys,
            )
            code = 0
            names = {}
            experiments = demo_calendar() if args.include_experiments else None
        else:
            book = Ledger(
                paths,
                start,
                end,
                zone,
                progress=args.lang,
                similarity=args.similarity,
                episodes=args.episodes,
            )
            code = book.code
            if code == 4:
                print(
                    (
                        "No readable logs. Check --home or --input and access to JSONL or JSONL.ZST."
                        if args.lang == "en"
                        else "Нет доступных журналов. Проверьте --home или --input и доступ к JSONL или JSONL.ZST."
                    ),
                    file=sys.stderr,
                )
                return code
            report = book.report(
                config=config,
                include_growth=args.json is not None,
                release_records=not (args.episodes or args.similarity),
            )
            if args.episodes:
                episode_keys = book.episode_keys()
            names = projects.local_names(book, config) if args.local_names else {}
            experiments = (
                projects.results(book, paths, include_status=True)
                if args.include_experiments
                else None
            )
            if args.local_map is not None:
                local_map = {alias: key[-6:] for key, alias in book.aliases.items()}
            # Release private records before materializing the self-contained HTML.
            del book
        contents = [
            render(
                report,
                demo,
                names,
                experiments,
                lang=args.lang,
                episodes=args.episodes,
                episode_keys=episode_keys,
                as_bytes=True,
                release_calls=not demo and args.json is None,
            )
        ]
        if not demo and args.json is not None:
            contents.append(json.dumps(report))
        if not demo and args.local_map is not None:
            contents.append(json.dumps(local_map))

        # Recheck every destination before writing any output after a long scan.
        targets = destinations(args, paths)
        for out, data in zip(targets, contents, strict=True):
            if isinstance(data, str):
                data = data.encode()
            if args.force:
                atomic(out, data)
            else:
                with out.open("xb") as stream:
                    stream.write(data)
    except FileExistsError:
        print(
            (
                "File already exists. Choose another name or use --force to replace all specified outputs."
                if args.lang == "en"
                else "Файл уже существует. Выберите новое имя. Для явной замены всех указанных файлов используйте --force."
            ),
            file=sys.stderr,
        )
        return 5
    except UnsafeOutput:
        print(
            (
                "Invalid destination. Choose separate files outside logs, configuration and AGENTS.md. Use .json or .txt for --local-map."
                if args.lang == "en"
                else "Недопустимое назначение. Укажите разные файлы вне журналов, отдельно от конфигурации и AGENTS.md. Для --local-map нужен .json или .txt."
            ),
            file=sys.stderr,
        )
        return 5
    except (OSError, RuntimeError):
        print(
            (
                "Cannot write. Choose an existing writable folder and check disk space."
                if args.lang == "en"
                else "Недоступна запись. Выберите существующую папку с правом записи и проверьте свободное место."
            ),
            file=sys.stderr,
        )
        return 5
    except (OverflowError, ValueError):
        print(
            (
                "Cannot build report. Check arguments and try a shorter period."
                if args.lang == "en"
                else "Не удалось сформировать отчёт. Проверьте параметры и сократите период."
            ),
            file=sys.stderr,
        )
        return 5
    print(json.dumps({"coverage": report["coverage"], "totals": report["totals"]}))
    if args.open:
        try:
            if not webbrowser.open(targets[0].resolve().as_uri()):
                raise webbrowser.Error
        except (OSError, webbrowser.Error):
            print(
                (
                    "Report saved. Open the HTML file manually."
                    if args.lang == "en"
                    else "Отчёт сохранён. Откройте HTML вручную."
                ),
                file=sys.stderr,
            )
    return code


def doctor(args):
    logger.info(
        "Checking runtime only. No session scan."
        if args.lang == "en"
        else "Проверка среды без чтения сеансов."
    )
    data = {"python": platform.python_version(), "system": platform.system()}
    if args.json:
        print(
            json.dumps(
                {
                    "version": VERSION,
                    "status": "ok",
                    "coverage": {"scope": "runtime"},
                    "warnings": [],
                    "data": data,
                }
            )
        )
    else:
        print(f"{NAME} {VERSION} | Python {data['python']} | {data['system']}")
    return 0

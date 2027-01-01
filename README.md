# <img src="assets/brand/logo.svg" width="40" height="40" alt=""> AI Black Box

**English** · [Русский](README.ru.md) · [Release candidate 1.0.0-rc.1](docs/versions/v1.0.0-rc.1.md)

[![Apache 2.0](assets/brand/license.svg)](LICENSE) ![Python 3.12–3.13](assets/brand/python.svg) ![Windows x64](assets/brand/platform.svg)

**See where your Codex tokens go.** Find the largest uncached input, compare adjacent calls and inspect how much work came from subagents. AI Black Box reads local sessions and builds a self-contained HTML report.

[Run the demo](#run-the-demo) · [Watch the walkthrough](assets/animations/walkthrough.gif) · [Mobile view](assets/screenshots/mobile.png)

![Synthetic Codex report with an uncached input peak of 138,000 tokens](assets/screenshots/overview.png)

In the demo, choose **Neighbors**. Call 15 in stream L003 has 138,000 uncached input tokens. The preceding call has 5,973 and the next has 110,892. Choose **Describe peak** to see what the logs can explain. A cache miss alone does not identify its cause.

[Inspect a call](assets/screenshots/episode.png) · [Explore projects](assets/screenshots/projects.png) · [Brand guide](assets/brand/BRAND.md)

## First steps in the report

1. Check coverage and dates. Select Neighbors at the peak to compare input, cache and signals. Escape returns to the selection.
2. Open Recommendations. Compare usage shares, recurrence and risk. Scenario percentages are examples you control.
3. Choose Review Codex request on an applicable suggestion. Verify the project before sharing. The demo disables copying. Diagnostic peaks offer an issue draft only.
4. Compare completed weeks in the calendar. Optionally enter counts of tasks requiring another fix. Reloading the page clears those manual entries.

## Import another source

Run `ai-black-box import-usage --source claude-code --input logs/session.jsonl --out usage.html --lang en`. See [24 export profiles](docs/versions/v0.8.0.md), including Gemini CLI, OpenCode, Cursor CSV and API responses. This separate numeric summary does not infer delegation or project activity. [IDE, proxy and OTLP compatibility](docs/versions/v0.8.4.md). [Review coverage](docs/versions/v0.8.5.md). All profiles are experimental. Run `ai-black-box import-profiles --lang en` or check the [verification register](docs/versions/v0.8.7.md).

## Run the demo

**The Windows EXE is unsigned.** Check the ZIP against its trusted SHA-256 list. [Observation check](docs/versions/v0.15.0.md) · [Field study](docs/versions/v0.15.9.md) · [Reliability](docs/versions/v0.16.10.md) · [Compatibility](docs/COMPATIBILITY.md). Use `--lang en` with `demo` or `scan` for English. Russian is the default. Switching languages in the report reopens the same data offline and applies any filters saved for that language. The proposed AGENTS.md text remains in Russian. [Website build guide](docs/PAGES.md). The demo uses synthetic data and works without a Codex account.

**Windows x64.** [First run and SHA-256 verification](START-HERE.en.md). Verify the ZIP against the external SHA-256 file from a trusted source. Extract the entire archive, keep `_internal` beside the executable and open `demo-en.html` in Edge. Before starting the EXE, run `./CHECK-RUNTIME.ps1` in 64-bit PowerShell. Requires [Microsoft Visual C++ Redistributable v14 x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170) version 14.44.35211.0 or later. If missing or outdated, install or repair the x64 package from Microsoft, then repeat the check. The script makes no changes. If scripts are blocked, keep Windows protections enabled and check Installed apps or contact your administrator. The HTML demo needs no runtime.

To generate a fresh example, run these commands from the extracted application folder.

```powershell
.\ai-black-box.exe doctor --json
.\ai-black-box.exe demo --lang en --out example.html --open
```

**From source.** Install uv and Python 3.12 or 3.13. In the source checkout, run the following commands.

```powershell
uv sync --locked --no-dev
uv run --locked --no-dev ai-black-box demo --lang en --out example.html --open
```

The demo contains 1,620 calls and 33,379,519 uncached input tokens. Choose a new output name if the file already exists.

Exit code 3 indicates partial coverage, 4 means there are no readable logs and 5 calls for checking configuration or the output location. Use `scan --lang en --help` for options. English is available for CLI help and private previews with `--lang en`. JSON keys and the exact Russian AGENTS.md block are unchanged.

## Scan local sessions

```powershell
.\ai-black-box.exe scan --lang en --days 30 --out report.html --open
```

The CLI checks `sessions` and `archived_sessions` under `--home`, `CODEX_HOME` or `~/.codex`. Use `--input` for a specific directory, JSONL file or JSONL.ZST archive. Detailed usage requires `token_usage_record`. A log with only `token_count` cannot provide individual calls.

For a repeatable window, copy the exact arguments from the coverage section of your personal report. The start is inclusive and the end is exclusive. A day in `--days` is 24 hours.

```powershell
.\ai-black-box.exe scan --lang en --input D:\Logs --from 2026-01-01T00:00:00Z --to 2026-02-01T00:00:00Z --tz Europe/Moscow --out month.html --json month.json
```

| Scan exit | Meaning |
|---|---|
| 0 | Completed, including a valid empty window |
| 2 | Invalid arguments |
| 3 | Partial report saved. Check coverage before drawing conclusions |
| 4 | No readable sources |
| 5 | Export failed or destination rejected |

## Review episodes (optional)

Open [Uncached usage](docs/versions/v0.6.2.md) for the largest calls, including stream starts and turn boundaries. Open [Context growth](docs/versions/v0.6.0.md) to inspect the largest input increases. The report separates measured changes, annotated token spans and unknown growth. Event timing alone does not identify a source. Export a numeric snapshot with `scan --json history.json --out history.html`, then check it offline with `replay-growth --input history.json --lang en`. In **Context growth**, expand [Tool output size](docs/versions/v0.6.3.md) to compare six groups.

Choose [Current selection](docs/versions/v0.6.4.md) in Context growth to compare adjacent calls by project, date and role.

[Validation results](docs/versions/v0.6.5.md) cover paired attribution tests, a no-label baseline and offline benchmarks through 500,000 calls.

[Delegation](docs/versions/v0.7.5.md) shows stream links, own and descendant usage, and all continuous overlap intervals per pair. Use Compare branches to check combined time, peak streams and unique ending calls across the snapshot, a conversation or a task.

Open **Delegation → Overlap review queue** to filter by project and date, pick a task and relationship and review both streams. Sort by duration, uncached input or matches when comparison is enabled.

Choose a verdict for each fragment and filter by review status. Verdicts stay in the open tab and clear on reload or language change. They never authorize edits.

Run `demo --similarity --lang en --out demo.html` or add `--similarity` to a scan. Compare tool requests and outputs separately for each pair and fragment. Waits are excluded. Matches need human review.

Run `demo --episodes --lang en --out episodes.html` or add `--episodes` to a scan. Expand **Episodes to review** to inspect calls from the entire snapshot. With this option the scanner compares tool result text locally using a random key per scan. Neither the text nor fingerprints are exported. Matching results can reflect useful work. [Examples, accuracy and limits](docs/versions/v0.4.1.md).

## Compare experiments and model token usage

Run `demo --include-experiments --lang en --out calendar.html` for a synthetic calendar. Expand the daily charts in a completed experiment to compare both weeks and inspect task and call percentiles. Add `--include-experiments` to scan to see the history for matching projects and sources. The [calendar and scenario calculator](docs/versions/v0.5.3.md) separate checked measurements from assumptions. In the calculator, choose **By source** to compare three sets of assumptions for repeated calls, tool output, context and cache. Open **Recommendation priorities** to rank the selected calls by project and action, adjust savings assumptions and inspect a test and rollback plan. The selection menu links to Priorities, Scenarios and Calendar. A new report never starts or checks an experiment. Manual checks save interim counts. Model mix, task volume and task size are checked before reporting a change.

## Read the report

- **Uncached input (U)** equals input minus cached input. It does not tell you how much of a subscription was charged.
- **Projects** groups calls by Git root or working directory. A conversation can span projects. P00 indicates an unknown directory. Aliases can change between scans. Project comparisons use completed tasks in two full seven-day windows.
- **Conversations** shows parent and child streams. Use the class filter to investigate peaks after pauses (A), after compaction (B) or other peaks (C). D covers the remaining calls.
- **Daily chart.** Use arrow keys and Enter to select a day. Hatching marks missing observations. Escape closes dialogs. The table and CSV follow the current filters.
- **Action Center** shows evidence, limitations and a suggested next step. Review the exact change before applying it. The report does not edit your project.

## Privacy and optional Codex skill

The CLI processes logs locally without telemetry. Even pseudonymous reports include exact times and usage. Keep logs, HTML, CSV, JSON, private maps and screenshots of your own sessions private. `--local-names` adds names to HTML. `--local-map` writes a separate sensitive mapping. `--include-experiments` adds experiment history. `--force` permits replacing existing output files.

To use the optional skill, copy `skills/ai-black-box` to `.agents/skills/ai-black-box` in the intended project. Check for an existing installation first. Put the CLI on PATH and start a new Codex chat. The compact result becomes visible to Codex. Try `$ai-black-box Diagnose this project without editing files.`

From a project directory with the CLI on PATH, start with a read-only check.

```powershell
ai-black-box diagnose --project . --json
Run `ai-black-box field-study --project .` for the last 30 days. Repeat `--project` for other directories. Cost per successful task requires reviewed outcomes.

Use `experiment check --read-only` to inspect without updating state. Review `baseline_changes` and `personal.blockers`. Omit `--quality` in this mode.

```

For an applicable rule, use `ai-black-box action preview trim-output --project . --local-preview --lang en`. Only an approved preview should be applied. An experiment compares two fixed 168-hour windows. Run `ai-black-box experiment list --project . --json` to find the ID and `ai-black-box experiment check E_ID --project . --json` to check it. Replace E_ID with your ID. There is no background monitor. Check task quality and cohort size before interpreting changes. Use `experiment revert` only for an explicitly requested rollback.

## Project information

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Release checks](docs/RELEASE-CHECKS.md)

AI Black Box is licensed under [Apache 2.0](LICENSE). [Third-party terms](NOTICE.md) apply to the corresponding components. Use synthetic examples when reporting problems.

<details>
<summary>Version notes</summary>

[Platform results, installation, upgrades and removal](docs/versions/v0.9.0.md) · [Audit metrics](docs/versions/v0.9.1.md) · [12 tasks](docs/versions/v0.9.2.md) · [Paired trials](docs/versions/v0.9.3.md) · [SpannerCG trial](docs/versions/v0.9.4.md) · [Trial quality](docs/versions/v0.9.5.md) · [Weekly observation](docs/versions/v0.9.6.md) · [Evidence report](docs/versions/v0.9.7.md) · [ParcelTown benchmark](docs/versions/v0.9.8.md) · [Readiness audit](docs/versions/v0.9.9.md) · [Queue performance](docs/versions/v0.10.0.md) · [Scan performance](docs/versions/v0.10.1.md) · [Offline reports](docs/versions/v0.10.2.md) · [Performance audit](docs/versions/v0.10.3.md) · [Task trials](docs/versions/v0.10.4.md) · [Offline lab](docs/versions/v0.11.0.md) · [Project retrospective](docs/versions/v0.11.1.md) · [Historical tasks](docs/versions/v0.11.2.md) · [Quality checks](docs/versions/v0.11.3.md) · [Review pairs](docs/versions/v0.11.4.md) · [Tests and diagnostics](docs/versions/v0.11.5.md) · [Delegation trials](docs/versions/v0.11.6.md) · [Search trials](docs/versions/v0.11.7.md) · [Context trials](docs/versions/v0.11.8.md) · [Failure analysis](docs/versions/v0.11.8.1.md) · [Contract trials](docs/versions/v0.11.8.2.md) · [Holdout trials](docs/versions/v0.11.9.md) · [Search diagnostics](docs/versions/v0.11.10.md) · [Adaptive context](docs/versions/v0.11.11.md) · [Search budgets](docs/versions/v0.11.12.md) · [Live search](docs/versions/v0.11.13.md) · [Diagnostic filtering](docs/versions/v0.11.14.md) · [Independent evaluation](docs/versions/v0.11.15.md) · [Recommendation evidence](docs/versions/v0.12.0.md) · [Recommendation priorities](docs/versions/v0.12.1.md) · [Personal evaluation](docs/versions/v0.12.2.md) · [Diagnostic integrity](docs/versions/v0.12.3.md) · [Result provenance](docs/versions/v0.12.4.md) · [Diagnostic search](docs/versions/v0.12.5.md) · [Series acceptance](docs/versions/v0.12.6.md) · [Empty responses](docs/versions/v0.13.0.md) · [Context request validation](docs/versions/v0.13.1.md) · [Targeted context](docs/versions/v0.13.2.md) · [Cross-file links](docs/versions/v0.13.3.md) · [One follow-up](docs/versions/v0.13.4.md) · [Blind retrieval](docs/versions/v0.13.5.md) · [Live context pilot](docs/versions/v0.13.6.md) · [Single-call retrieval](docs/versions/v0.13.7.md) · [Code selection limits](docs/versions/v0.13.8.md) · [0.14 series](docs/versions/v0.14.8.md)

</details>

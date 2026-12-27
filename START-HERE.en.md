# First run · AI Black Box 0.1.0-rc.8 for Windows x64

[Русский](START-HERE.md) · [English overview](README.md)

## Check the download

This is an unsigned local candidate. Use a trusted copy of the checksum file. Keep it beside the ZIP and run these commands in PowerShell.

~~~powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\AI-Black-Box-v0.1.0-rc.8-Windows-x64.zip
Get-Content .\AI-Black-Box-v0.1.0-rc.8-SHA256SUMS.txt
~~~

Compare all 64 hexadecimal digits with the Windows ZIP entry. Stop on any difference. A matching digest checks integrity. It does not identify the publisher. If Windows blocks the download or the source is uncertain, keep the protections enabled and verify the source. See THIRD-PARTY.md and licenses/ for bundled components.

## Try the built-in example

Extract the entire ZIP into a writable folder. Keep _internal beside ai-black-box.exe. Open demo-en.html in Edge. The sample uses synthetic data and needs no Codex account or Python installation.

Before starting the EXE, run `./CHECK-RUNTIME.ps1` in 64-bit PowerShell. Requires [Microsoft Visual C++ Redistributable v14 x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170) version 14.44.35211.0 or later. If missing or outdated, install or repair the x64 package from Microsoft, then repeat the check. The script makes no changes. If scripts are blocked, keep Windows protections enabled and check Installed apps or contact your administrator. The HTML demo needs no runtime.

In the extracted ai-black-box folder, open PowerShell and run

~~~powershell
.\ai-black-box.exe --version
.\ai-black-box.exe doctor --json
.\ai-black-box.exe demo --lang en --out example.html --open
~~~

Expect 0.1.0rc8 in the CLI, status ok in doctor and 1,620 calls in the demo. Select Inspect to see the peak of 138,000 uncached input tokens. The full sample has 33,379,519 uncached input tokens. Choose a fresh filename for each run. If the browser does not open, open the saved HTML manually.

## Scan your own sessions

~~~powershell
.\ai-black-box.exe scan --lang en --days 30 --out report.html --open
.\ai-black-box.exe scan --lang en --help
~~~

Logs need token_usage_record for per-call analysis. Check coverage before interpreting totals. Changing the language reopens the saved data and clears filters. The CLI uses Russian by default. The exact proposed AGENTS.md text stays in Russian, even when explanatory text is English. Review the exact block before approval.

| Exit | What to do |
|---|---|
| 2 | Check syntax, date range and time zone with --help. |
| 3 | Coverage is incomplete. Inspect skipped records in the report. |
| 4 | No readable logs. Check --home or --input, permissions and the selected period. |
| 5 | Check the output directory, configuration and existing files. Use a new name. --force allows replacement. |

## Privacy and feedback

Keep personal HTML, CSV, JSON, project maps, logs and screenshots private. Reports include exact times. Installing the optional skill is unnecessary for local analysis. Information sent to Codex becomes visible to Codex.

After publication use GitHub Issues for ordinary bugs. Reproduce with the built-in demo and include version, OS, browser, steps, expected and observed results. For sensitive problems follow [SECURITY.md](SECURITY.md).

Run `./CHECK-INSTALL.ps1` in the extracted folder to check both demos without reading any sessions. The expected JSON result is `passed`.

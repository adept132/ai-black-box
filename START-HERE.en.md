# First run · AI Black Box 1.0.0-rc.3 for Windows x64

[Русский](START-HERE.md) · [English overview](README.md)

[How to inspect adjacent calls and return to your selection](docs/versions/v0.1.2.md)

## Check the download

The Windows EXE is unsigned. Use a trusted copy of the checksum file. Keep it beside the ZIP and run these commands in PowerShell.

~~~powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\AI-Black-Box-v1.0.0-rc.3-Windows-x64.zip
Get-Content .\AI-Black-Box-v1.0.0-rc.3-SHA256SUMS.txt
~~~

Compare all 64 hexadecimal digits with the Windows ZIP entry. Stop on any difference. A matching digest checks integrity. It does not identify the publisher. If Windows blocks the download or the source is uncertain, keep the protections enabled and verify the source. See THIRD-PARTY.md and licenses/ for bundled components.

## Try the built-in example

Extract the entire ZIP into a writable folder. Keep _internal beside ai-black-box.exe. Open demo-en.html in Edge. The sample uses synthetic data and needs no Codex account or Python installation.

Before starting the EXE, run `./CHECK-RUNTIME.ps1` in 64-bit PowerShell. Requires [Microsoft Visual C++ Redistributable v14 x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170) version 14.44.35211.0 or later. If missing or outdated, install or repair the x64 package from Microsoft, then repeat the check. The script makes no changes. If scripts are blocked, keep Windows protections enabled and check Installed apps or contact your administrator. The HTML demo needs no runtime.

### Verify the installation

Run `.\CHECK-INSTALL.ps1` in 64-bit PowerShell from the folder containing the EXE. No session logs are required. Expect one JSON object with `result = passed`, version 1.0.0rc3 and languages en and ru. The script checks 1,620 calls and 33,379,519 uncached input tokens for each language.

- For `Incomplete package` or `Version mismatch`, verify the SHA-256 and extract the entire ZIP into a new folder. Keep different versions in separate folders.
- If Windows or SmartScreen blocks the app, stop and record the warning without personal paths. Keep protections enabled.

### If PowerShell blocks scripts

For “running scripts is disabled”, keep the policy unchanged and skip both PS1 files. Check Microsoft Visual C++ x64 in Settings → Apps → Installed apps. To see the version, use a 64-bit terminal.

~~~powershell
reg.exe query HKLM\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64
~~~

Look for Installed = 0x1 and Version v14.44.35211.0 or higher. If missing or outdated, install the x64 package from Microsoft using the link above or contact your administrator. Check again after installation. If the EXE is blocked, preview demo-en.html instead.

### Check the CLI manually

In the extracted folder, run these commands as a standard user. They do not read Codex history.

~~~powershell
.\ai-black-box.exe --version
.\ai-black-box.exe doctor --json
.\ai-black-box.exe demo --lang en --out example.html --open
.\ai-black-box.exe demo --lang ru --out example-ru.html
~~~

Expect 1.0.0rc3 in the CLI, status ok in doctor and 1,620 calls in the demo. Select Neighbors to see the peak of 138,000 uncached input tokens. The full sample has 33,379,519 uncached input tokens. Choose a fresh filename for each run. If the browser does not open, open the saved HTML manually.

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

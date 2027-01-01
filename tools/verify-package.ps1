param(
    [Parameter(Mandatory=$true)][string]$Zip,
    [Parameter(Mandatory=$true)][string]$Destination,
    [string]$Version = '1.0.0rc2',
    [string]$Checksum = "$Zip.sha256"
)
$ErrorActionPreference = 'Stop'
$line = Get-Content -LiteralPath $Checksum | Where-Object {
    ($_ -split '\s+',2)[1] -eq (Split-Path -Leaf $Zip)
}
if (@($line).Count -ne 1 -or ($line -split '\s+')[0] -ne (Get-FileHash -Algorithm SHA256 -LiteralPath $Zip).Hash) {
    throw 'SHA-256 mismatch or missing entry'
}
if (Test-Path -LiteralPath $Destination) {throw 'Choose a new extraction folder'}
Expand-Archive -LiteralPath $Zip -DestinationPath $Destination
$root = Join-Path $Destination 'ai-black-box'
foreach ($name in @('_internal','CHECK-RUNTIME.ps1','CHECK-INSTALL.ps1','docs/SELF-TEST.md','docs/TASKS.md','docs/PILOT.md','docs/PILOT.html','demo.html','demo-en.html','START-HERE.en.md','licenses/orjson-3.13.0-cargo.txt','README.md','README.ru.md','assets/brand/icon.ico','assets/social/github-preview.png','assets/screenshots/overview.png','assets/animations/walkthrough.gif','LICENSE','NOTICE.md','SECURITY.md','CONTRIBUTING.md','CODE_OF_CONDUCT.md','docs/DEPENDENCIES.md','START-HERE.md','THIRD-PARTY.md','licenses/Python.txt','skills/ai-black-box/SKILL.md')) {
    if (!(Test-Path -LiteralPath (Join-Path $root $name))) {throw "Missing $name"}
}
# Compare the complete file set before starting any executable.
$root = (Resolve-Path -LiteralPath $root).Path
$index = Join-Path $root 'FILES.sha256'
$expected = @{}
foreach ($entry in (Get-Content -LiteralPath $index -Encoding UTF8)) {
    if ($entry -notmatch '^([0-9a-f]{64})  (.+)$') {throw 'Invalid file index'}
    $expected.Add($Matches[2], $Matches[1])
}
$actual = Get-ChildItem -LiteralPath $Destination -Recurse -File -Force
foreach ($file in $actual) {
    if ($file.Name -match '^(vcruntime|msvcp|concrt|api-ms-win-|ucrtbase).*\.dll$') {throw 'Unexpected runtime DLL'}
    if ($file.Name -eq 'direct_url.json') {throw 'Private installation metadata in package'}
    if ($file.FullName -eq $index) {continue}
    if (!$file.FullName.StartsWith($root + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Unexpected file outside application folder'
    }
    $relative = $file.FullName.Substring($root.Length + 1).Replace('\','/')
    if (!$expected.ContainsKey($relative)) {throw 'Unexpected package file'}
    if ($expected[$relative] -ne (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash) {
        throw 'Package file checksum mismatch'
    }
    $expected.Remove($relative)
}
if ($expected.Count) {throw 'Incomplete package'}
$license = Join-Path $root 'LICENSE'
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $license).Hash -ne 'CFC7749B96F63BD31C3C42B5C471BF756814053E847C10F3EB003417BC523D30') {
    throw 'Expected canonical Apache License 2.0'
}
$notices = Get-Content -LiteralPath (Join-Path $root 'THIRD-PARTY.md') -Raw -Encoding UTF8
if ($notices -match 'REVIEW REQUIRED') {
    Write-Warning 'Unreviewed native dependency version. Review THIRD-PARTY.md before publication.'
}
$links = [regex]::Matches($notices, '\((licenses/[^)]+)\)')
if (!$links.Count) {throw 'Missing license inventory'}
foreach ($link in $links) {
    $notice = Get-Item -LiteralPath (Join-Path $root $link.Groups[1].Value)
    if ($notice.PSIsContainer -or !$notice.Length) {throw 'Empty notice'}
}
foreach ($file in $actual) {
    if ($file.Extension -in '.dll','.pyd') {
        $name = $file.FullName.Substring($root.Length + 1).Replace('\','/')
        if (("- " + $name) -cnotin ($notices -split '\r?\n')) {throw 'Unlisted native component'}
    }
}
& (Join-Path $root 'CHECK-RUNTIME.ps1')
$exe = Join-Path $root 'ai-black-box.exe'
if (!(Select-String -LiteralPath (Join-Path $root 'demo-en.html') -SimpleMatch '<html lang="en">' -Quiet)) {throw 'English demo missing'}
$previous = $env:Path
$previousHome = $env:CODEX_HOME
try {
    $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
    $env:CODEX_HOME = Join-Path $Destination 'empty'
    $info = & $exe doctor --json | ConvertFrom-Json
    if ($LASTEXITCODE -or $info.version -ne $Version -or $info.status -ne 'ok') {throw 'Doctor failed'}
    $example = Join-Path $Destination 'first demo.html'
    $report = & $exe demo --out $example | ConvertFrom-Json
    if ($LASTEXITCODE -or $report.totals.calls -ne 1620 -or $report.totals.uncached -ne 33379519 -or !(Test-Path -LiteralPath $example)) {throw 'Demo failed'}
    $diagnostic = [System.Diagnostics.ProcessStartInfo]::new()
    $diagnostic.FileName = (Resolve-Path -LiteralPath $exe).Path
    $diagnostic.WorkingDirectory = (Resolve-Path -LiteralPath $Destination).Path
    $diagnostic.Arguments = 'scan --project-config PRIVATE_missing.json'
    $diagnostic.UseShellExecute = $false
    $diagnostic.CreateNoWindow = $true
    $diagnostic.RedirectStandardError = $true
    $diagnostic.StandardErrorEncoding = [Text.UTF8Encoding]::new($false, $true)
    $probe = [System.Diagnostics.Process]::Start($diagnostic)
    try {
        $message = $probe.StandardError.ReadToEnd()
        $probe.WaitForExit()
        if ($probe.ExitCode -ne 5 -or $message -notmatch '--project-config' -or $message -match 'PRIVATE_|Scan ') {
            throw 'Invalid diagnostic or disclosure of a private argument'
        }
    } finally {
        $probe.Dispose()
    }
    # Check the actual stdout of a fresh process, including accidental host output.
    $shell = (Get-Process -Id $PID).Path
    $output = & $shell -NoProfile -NonInteractive -File (Join-Path $root 'CHECK-INSTALL.ps1')
    if ($LASTEXITCODE -ne 0) {throw 'First-run check failed'}
    $install = ($output -join [Environment]::NewLine) | ConvertFrom-Json
    if ($install.result -ne 'passed' -or $install.version -ne $Version -or
        $install.calls -ne 1620 -or $install.uncached -ne 33379519 -or
        ($install.demoLanguages -join ',') -ne 'en,ru') {throw 'Unexpected first-run JSON'}
    Write-Output "Verified $Version, SHA-256, file index, notices, doctor and demo without Python or Codex on PATH"
} finally {
    $env:Path = $previous
    $env:CODEX_HOME = $previousHome
}

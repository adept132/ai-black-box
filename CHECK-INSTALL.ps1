# Run from a freshly extracted directory. Report only non-identifying results.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$expectedVersion = '0.11.8.2'
foreach ($name in 'CHECK-RUNTIME.ps1','ai-black-box.exe','_internal/python313.dll','demo.html','demo-en.html') {
    if (!(Test-Path -LiteralPath (Join-Path $root $name) -PathType Leaf)) {
        throw "Incomplete package ($name). Extract the entire ZIP into a new folder."
    }
}
$null = & (Join-Path $root 'CHECK-RUNTIME.ps1')
$exe = Join-Path $root 'ai-black-box.exe'
$previousHome = $env:CODEX_HOME
$oldPath = $env:PATH
$folder = Join-Path ([IO.Path]::GetTempPath()) ('ABB smoke ' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $folder | Out-Null
try {
    $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
    $env:CODEX_HOME = Join-Path $folder 'empty'
    $info = & $exe doctor --json | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or $info.status -ne 'ok') {throw 'Runtime diagnostic failed'}
    if ($info.version -ne $expectedVersion) {throw 'Version mismatch. Extract the entire ZIP into a new folder.'}
    foreach ($lang in 'en','ru') {
        $out = Join-Path $folder "$lang.html"
        $demo = & $exe demo --lang $lang --out $out | ConvertFrom-Json
        if ($LASTEXITCODE -ne 0 -or $demo.totals.calls -ne 1620 -or $demo.totals.uncached -ne 33379519) { throw 'Unexpected demo result' }
        if (!(Select-String -LiteralPath $out -SimpleMatch ('<html lang="' + $lang + '">') -Quiet)) {throw 'Unexpected report language'}
    }
    [pscustomobject]@{
        version = $info.version
        osBuild = [Environment]::OSVersion.Version.Build
        x64 = [Environment]::Is64BitProcess
        demoLanguages = @('en','ru')
        calls = $demo.totals.calls
        uncached = $demo.totals.uncached
        result = 'passed'
    } | ConvertTo-Json
} finally {
    $env:CODEX_HOME = $previousHome
    $env:PATH = $oldPath
    foreach ($lang in 'en','ru') {
        $path = Join-Path $folder "$lang.html"
        if (Test-Path -LiteralPath $path -PathType Leaf) { Remove-Item -LiteralPath $path }
    }
    if (!(Get-ChildItem -LiteralPath $folder -Force)) { Remove-Item -LiteralPath $folder }
}

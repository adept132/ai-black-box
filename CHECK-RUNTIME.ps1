# Read-only preflight for Windows x64. No downloads or registry changes.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$minimum = [version]'14.44.35211.0'
$download = 'https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170'
if (![Environment]::Is64BitProcess -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') {
    throw 'Run this check in 64-bit PowerShell on Windows x64.'
}
$reg = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64' -ErrorAction SilentlyContinue
$version = $null
$ready = $reg.Installed -eq 1 -and [version]::TryParse(([string]$reg.Version).TrimStart('v','V'), [ref]$version) -and $version -ge $minimum
foreach ($name in 'vcruntime140.dll','vcruntime140_1.dll') {
    $item = Get-Item -LiteralPath (Join-Path ([Environment]::SystemDirectory) $name) -ErrorAction SilentlyContinue
    if (!$item -or $item.VersionInfo.FileVersionRaw -lt $minimum) { $ready = $false }
}
if (!$ready) {
    throw "Install or repair Microsoft Visual C++ Redistributable v14 x64 ($minimum or newer), then repeat the check. $download"
}
Write-Output "Visual C++ Redistributable x64 $version detected."

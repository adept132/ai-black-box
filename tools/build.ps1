param([string]$Destination="dist")
$ErrorActionPreference="Stop"
$root=Join-Path $Destination "ai-black-box"
if (Test-Path -LiteralPath $root) {throw 'Choose a fresh output directory'}
& ./CHECK-RUNTIME.ps1
$icon = (Resolve-Path -LiteralPath 'assets/brand/icon.ico').Path
# Keep unrelated SDK and application DLLs from the caller's PATH out of the bundle.
$uv = (Get-Command uv -CommandType Application | Select-Object -First 1).Source
# Only METADATA is needed by importlib.metadata.version. An editable install's
# direct_url.json contains the private source directory.
$metadata = & $uv run --locked python -c "from importlib.metadata import distribution; d=distribution('ai-black-box'); print(next(str(d.locate_file(f)) for f in d.files if f.name=='METADATA'))"
if ($LASTEXITCODE -or !$metadata) {throw 'Package metadata not found'}
$folder = Split-Path -Leaf (Split-Path -Parent $metadata)
$savedPath = $env:Path
try {
    $env:Path = "$env:SystemRoot\System32;$env:SystemRoot"
    & $uv run --locked pyinstaller --log-level WARN --noconfirm --onedir --icon $icon --name ai-black-box --distpath build/collected --workpath build/pyinstaller --specpath build --add-data "${metadata}:$folder" --collect-data ai_black_box --collect-data tzdata tools/entry.py
    if ($LASTEXITCODE) {throw 'Packaging failed'}
} finally {
    $env:Path = $savedPath
}
uv run --locked python tools/notices.py build/collected/ai-black-box $root
if ($LASTEXITCODE) {throw 'Notice collection failed'}
& (Join-Path $root "ai-black-box.exe") doctor --json
if ($LASTEXITCODE) {throw 'Smoke test failed'}
& (Join-Path $root "ai-black-box.exe") demo --out (Join-Path $root "demo.html") --force
if ($LASTEXITCODE) {throw 'Demo failed'}
& (Join-Path $root "ai-black-box.exe") demo --lang en --out (Join-Path $root "demo-en.html") --force
if ($LASTEXITCODE) {throw 'English demo failed'}
uv run --locked python tools/package.py $root
if ($LASTEXITCODE) {throw "Package staging failed"}
Compress-Archive -Path $root -DestinationPath (Join-Path $Destination 'AI-Black-Box-Windows-x64.zip') -Force

$zip = Join-Path $Destination 'AI-Black-Box-Windows-x64.zip'
$hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
"$hash  AI-Black-Box-Windows-x64.zip" | Set-Content -LiteralPath "$zip.sha256" -Encoding ascii

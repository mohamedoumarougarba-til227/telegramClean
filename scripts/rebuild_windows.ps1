param([string]$QtReplacementDir = "")
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$python = Join-Path $PWD ".release-venv/Scripts/python.exe"
if (-not (Test-Path $python)) {
  py -3.12 -m venv .release-venv
  if ($LASTEXITCODE -ne 0) { throw "Python 3.12.10 x64 is required" }
}
& $python -m pip install -r requirements-lock-windows.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }
& $python scripts/collect_release_materials.py
if ($LASTEXITCODE -ne 0) { throw "Source materials collection failed" }
if ($QtReplacementDir) {
  # Supply an ABI-compatible Qt/PySide build from corresponding sources.
  # Relative paths mirror site-packages (PySide6/... or shiboken6/...).
  $replacement = (Resolve-Path $QtReplacementDir).Path
  $site = (& $python -c "import sysconfig; print(sysconfig.get_path('platlib'))").Trim()
  $files = Get-ChildItem -LiteralPath $replacement -File -Recurse
  if (-not $files) { throw "Replacement directory is empty" }
  $prefix = $replacement.TrimEnd('\','/') + [IO.Path]::DirectorySeparatorChar
  foreach ($file in $files) {
    if (-not $file.FullName.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) { throw "Unexpected replacement path: $($file.FullName)" }
    $relative = $file.FullName.Substring($prefix.Length)
    if ($relative -notmatch '^(PySide6|shiboken6)[\\/]') { throw "Unexpected replacement path: $relative" }
    $target = Join-Path $site $relative
    if (-not (Test-Path -LiteralPath $target -PathType Leaf)) { throw "No corresponding installed file: $relative" }
    Copy-Item -LiteralPath $file.FullName -Destination $target -Force
    if ((Get-FileHash $file.FullName).Hash -ne (Get-FileHash $target).Hash) { throw "Replacement hash mismatch" }
  }
}
& $python -m PyInstaller --noconfirm --clean telegramClean.spec
if ($LASTEXITCODE -ne 0) { throw "Build failed" }
& $python scripts/audit_bundle.py
if ($LASTEXITCODE -ne 0) { throw "Bundle audit failed" }

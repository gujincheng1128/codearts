# build-win10.ps1 - data-safe build script.
# onedir COLLECT wipes dist\proxy-pool-studio, so user data files next to
# the exe are backed up first and restored after the build.
$ErrorActionPreference = "Continue"
$root   = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
$appdir = Join-Path $root "dist\proxy-pool-studio"
$data   = @("proxy_pool.db", "session_state.json", "config.toml")
$backup = Join-Path $root "dist\_data_backup"

# 1) backup user data
New-Item -ItemType Directory -Force -Path $backup | Out-Null
foreach ($f in $data) {
  $src = Join-Path $appdir $f
  if (Test-Path $src) { Copy-Item $src (Join-Path $backup $f) -Force; Write-Output "backup: $f" }
}

# 2) build (paths anchored to project root; never the caller's cwd).
#    AV sometimes transiently locks freshly written DLLs, so retry up to 3x.
$python = "G:\ruanjian\python-3.13\python3.13\python.exe"
$attempt = 0
while ($true) {
  $attempt++
  & $python -m PyInstaller --noconfirm --clean --distpath (Join-Path $root "dist") --workpath (Join-Path $root "build") (Join-Path $root "proxy-pool-studio-win10.spec") 2>&1 |
    Where-Object { "$_" -notmatch 'INFO:' } |
    Select-Object -Last 3
  if ($LASTEXITCODE -eq 0) { break }
  if ($attempt -ge 3) { throw "build failed after $attempt attempts" }
  Write-Output "attempt $attempt failed (likely AV transient lock), retrying in 10s..."
  Start-Sleep -Seconds 10
}

# 3) restore user data
foreach ($f in $data) {
  $bak = Join-Path $backup $f
  if (Test-Path $bak) { Copy-Item $bak (Join-Path $appdir $f) -Force; Write-Output "restore: $f" }
}
Remove-Item $backup -Recurse -Force -ErrorAction SilentlyContinue

# 4) smoke test
$exe = Join-Path $appdir "proxy-pool-studio.exe"
$p = Start-Process $exe -PassThru
Start-Sleep -Seconds 6
if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force; Write-Output "cold start: OK" } else { Write-Output "cold start: FAILED exit $($p.ExitCode)" }
Write-Output "done: $exe"

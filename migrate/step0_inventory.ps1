$ErrorActionPreference = "Continue"

$root = "C:\Users\Administrator\.codeartsdoer"
Write-Output "=== TOP LEVEL: $root ==="
if (Test-Path $root) {
  Get-ChildItem $root -Force | ForEach-Object {
    $size = 0
    if ($_.PSIsContainer) {
      $size = (Get-ChildItem $_.FullName -Recurse -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
    } else {
      $size = $_.Length
    }
    [PSCustomObject]@{ Name = $_.Name; Type = if($_.PSIsContainer){'Dir'}else{'File'}; SizeMB = [math]::Round($size/1MB,2) }
  } | Format-Table -AutoSize | Out-String -Width 200
} else {
  Write-Output "NOT FOUND: $root"
}

Write-Output "=== OTHER CANDIDATES ==="
$candidates = @(
  "$env:APPDATA\CodeArts",
  "$env:LOCALAPPDATA\CodeArts",
  "$env:APPDATA\CodeArtsAgent",
  "$env:LOCALAPPDATA\CodeArtsAgent",
  "$env:USERPROFILE\.codearts",
  "$env:USERPROFILE\.codearts-agent",
  "C:\ProgramData\CodeArts"
)
foreach ($p in $candidates) {
  if (Test-Path $p) { Write-Output "EXISTS: $p" }
}

Write-Output "=== D DRIVE TARGET ==="
$target = "D:\CodeArts\.codearts-doer-for-coding"
if (Test-Path $target) { Write-Output "EXISTS: $target" } else { Write-Output "MISSING: $target" }
$free = (Get-PSDrive D).Free
Write-Output ("D drive free: {0:N2} GB" -f ($free/1GB))
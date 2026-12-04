$ErrorActionPreference = "Continue"

Write-Output "=== postInstallFinisher.bat 内容 ==="
Get-Content "D:\CodeArts\codearts\CodeArts Agent\postInstallFinisher.bat" -ErrorAction SilentlyContinue
Write-Output ""
Write-Output "=== uninstallFinisher.bat 内容 ==="
Get-Content "D:\CodeArts\codearts\CodeArts Agent\uninstallFinisher.bat" -ErrorAction SilentlyContinue
Write-Output ""
Write-Output "=== 安装目录下 .codeartsdoer 内容 ==="
$d = "D:\CodeArts\codearts\CodeArts Agent\.codeartsdoer"
if (Test-Path $d) {
  Get-ChildItem $d -Force | Select-Object Name, @{N='Type';E={if($_.PSIsContainer){'Dir'}else{'File'}}}, LastWriteTime | Format-Table -AutoSize | Out-String -Width 200
} else { Write-Output "MISSING" }

Write-Output "=== 安装目录下 .codegraph 内容 ==="
$d = "D:\CodeArts\codearts\CodeArts Agent\.codegraph"
if (Test-Path $d) {
  Get-ChildItem $d -Force | Select-Object Name, @{N='Type';E={if($_.PSIsContainer){'Dir'}else{'File'}}}, LastWriteTime | Format-Table -AutoSize | Out-String -Width 200
} else { Write-Output "MISSING" }

Write-Output "=== 可能同步进程 ==="
Get-Process | Where-Object { $_.Name -match "sync|roboc|mirror|crystal|replica|eset|xcopy" } | Select-Object Name, Id, Path | Format-Table -AutoSize | Out-String -Width 200

Write-Output "=== 检查 D:\CodeArts\.codearts-doer-for-coding 与 C:\Users\Administrator\.codeartsdoer 是否软链接 ==="
cmd /c dir /a "D:\CodeArts\.codearts-doer-for-coding" 2>&1 | Out-String -Width 200
cmd /c dir /a "D:\CodeArts\.codearts-doer-for-coding\.codeartsdoer" 2>&1 | Out-String -Width 200
cmd /c dir /a "C:\Users\Administrator\.codeartsdoer" 2>&1 | Out-String -Width 200
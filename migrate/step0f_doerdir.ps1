$ErrorActionPreference = "Continue"

Write-Output "=== %APPDATA%\codearts-doer-for-coding 是否存在 ==="
$doer = "$env:APPDATA\codearts-doer-for-coding"
if (Test-Path $doer) {
  $size = (Get-ChildItem $doer -Recurse -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
  Write-Output ("EXISTS: {0} size={1:N2}MB" -f $doer, ($size/1MB))
  Get-ChildItem $doer -Force | Select-Object Name, @{N='Type';E={if($_.PSIsContainer){'Dir'}else{'File'}}} | Format-Table -AutoSize | Out-String -Width 200
} else { Write-Output "MISSING: $doer" }

Write-Output "=== 判断 AppData\Roaming\codearts-agent 是否符号链接 ==="
$agent = "$env:APPDATA\codearts-agent"
cmd /c dir /a $agent 2>&1 | Out-String -Width 200
cmd /c fsutil reparsepoint query $agent 2>&1 | Out-String -Width 200

Write-Output "=== D:\CodeArts\.codearts-doer-for-coding\codearts-agent-Roaming 顶层 ==="
$r = "D:\CodeArts\.codearts-doer-for-coding\codearts-agent-Roaming"
Get-ChildItem $r -Force | Select-Object Name, @{N='Type';E={if($_.PSIsContainer){'Dir'}else{'File'}}} | Format-Table -AutoSize | Out-String -Width 200

Write-Output "=== LOCALAPPDATA codearts 相关 ==="
Get-ChildItem "$env:LOCALAPPDATA" -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match "codearts|arts" } | Select-Object Name, @{N='Type';E={if($_.PSIsContainer){'Dir'}else{'File'}}} | Format-Table -AutoSize | Out-String -Width 200

Write-Output "=== 卸载注册表信息 ==="
$uninst = @("HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*", "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*", "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*")
Get-ItemProperty $uninst -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -match "CodeArts|codearts" } | Select-Object DisplayName, DisplayVersion, InstallLocation, UninstallString | Format-Table -AutoSize -Wrap | Out-String -Width 300

Write-Output "=== D:\CodeArts\codearts\CodeArts Agent\bin 内容 ==="
Get-ChildItem "D:\CodeArts\codearts\CodeArts Agent\bin" -Force | Select-Object Name, @{N='Type';E={if($_.PSIsContainer){'Dir'}else{'File'}}} | Format-Table -AutoSize | Out-String -Width 200

Write-Output "=== C:\CodeArts\gz 工作的进程及工作目录 (确认当前会话宿主) ==="
Get-Process -Id $PID | Select-Object Id, Name, Path | Format-Table -AutoSize | Out-String -Width 200
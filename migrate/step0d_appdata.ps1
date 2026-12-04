$ErrorActionPreference = "Continue"

Write-Output "=== AppData Roaming codearts-agent ==="
foreach ($d in @("$env:APPDATA\codearts-agent", "$env:LOCALAPPDATA\codearts-agent")) {
  if (Test-Path $d) {
    $size = (Get-ChildItem $d -Recurse -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
    Write-Output ("EXISTS: {0}  size={1:N2} MB" -f $d, ($size/1MB))
    Get-ChildItem $d -Force | Select-Object Name, @{N='Type';E={if($_.PSIsContainer){'Dir'}else{'File'}}} | Format-Table -AutoSize | Out-String -Width 200
  } else {
    Write-Output "MISSING: $d"
  }
}

Write-Output "=== D 盘目标 .codeartsdoer 是什么 ==="
$dt = "D:\CodeArts\.codearts-doer-for-coding\.codeartsdoer"
if (Test-Path $dt) {
  Get-ChildItem $dt -Force | Select-Object Name, @{N='Type';E={if($_.PSIsContainer){'Dir'}else{'File'}}} | Format-Table -AutoSize | Out-String -Width 200
  Write-Output "--- LastWriteTime of subdirs ---"
  Get-ChildItem $dt -Force | Select-Object Name, LastWriteTime | Format-Table -AutoSize | Out-String -Width 200
} else { Write-Output "MISSING: $dt" }

Write-Output "=== C 盘 .codeartsdoer 子目录 LastWriteTime(判断活跃度) ==="
Get-ChildItem "C:\Users\Administrator\.codeartsdoer" -Force | Select-Object Name, LastWriteTime | Format-Table -AutoSize | Out-String -Width 200

Write-Output "=== 启动器如何注入环境变量: 查找启动脚本/配置文件 ==="
$installDir = "D:\CodeArts\codearts\CodeArts Agent"
Get-ChildItem $installDir -Force | Select-Object Name, @{N='Type';E={if($_.PSIsContainer){'Dir'}else{'File'}}} | Format-Table -AutoSize | Out-String -Width 200
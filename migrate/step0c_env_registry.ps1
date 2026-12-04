$ErrorActionPreference = "Continue"

Write-Output "=== 环境变量 (Machine+User) 中含 codearts/arts 的 ==="
Get-ChildItem Env: | Where-Object { $_.Name -match "codearts|arts|agent" -or $_.Value -match "codearts|artsdoer" } | Format-Table Name, Value -AutoSize -Wrap | Out-String -Width 250
Write-Output "--- registry Machine env ---"
$reg = "HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
(Get-ItemProperty $reg).PSObject.Properties | Where-Object { $_.Name -notmatch "^PS" -and ($_.Name -match "codearts|arts" -or $_.Value -match "codearts|artsdoer") } | Format-Table Name, Value -AutoSize -Wrap | Out-String -Width 250
Write-Output "--- registry User env ---"
$regU = "HKCU:\Environment"
(Get-ItemProperty $regU).PSObject.Properties | Where-Object { $_.Name -notmatch "^PS" -and ($_.Name -match "codearts|arts" -or $_.Value -match "codearts|artsdoer") } | Format-Table Name, Value -AutoSize -Wrap | Out-String -Width 250

Write-Output "=== 注册表 Run 启动项 ==="
$runs = @("HKCU:\Software\Microsoft\Windows\CurrentVersion\Run", "HKLM:\Software\Microsoft\Windows\CurrentVersion\Run")
foreach ($r in $runs) {
  Write-Output "--- $r ---"
  (Get-ItemProperty $r -ErrorAction SilentlyContinue).PSObject.Properties | Where-Object { $_.Name -notmatch "^PS" } | Format-Table Name, Value -AutoSize -Wrap | Out-String -Width 250
}

Write-Output "=== 桌面/开始菜单快捷方式含 codearts 的 ==="
$lnkDirs = @("$env:USERPROFILE\Desktop", "$env:PUBLIC\Desktop", "$env:APPDATA\Microsoft\Windows\Start Menu\Programs", "C:\ProgramData\Microsoft\Windows\Start Menu\Programs")
foreach ($d in $lnkDirs) {
  Get-ChildItem $d -Recurse -Filter *.lnk -ErrorAction SilentlyContinue | Where-Object { $_.FullName -match "codearts|Arts" } | ForEach-Object {
    $sh = New-Object -ComObject WScript.Shell
    $t = $sh.CreateShortcut($_.FullName)
    [PSCustomObject]@{ Lnk = $_.FullName; Target = $t.TargetPath; Args = $t.Arguments; WorkDir = $t.WorkingDirectory }
  } | Format-Table -AutoSize -Wrap | Out-String -Width 250
}
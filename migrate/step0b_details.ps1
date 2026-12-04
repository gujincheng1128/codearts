$ErrorActionPreference = "Continue"

Write-Output "=== D:\CodeArts\.codearts-doer-for-coding 现状 ==="
$target = "D:\CodeArts\.codearts-doer-for-coding"
if (Test-Path $target) {
  Get-ChildItem $target -Force | ForEach-Object {
    $size = 0
    if ($_.PSIsContainer) {
      $size = (Get-ChildItem $_.FullName -Recurse -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
    } else { $size = $_.Length }
    [PSCustomObject]@{ Name = $_.Name; Type = if($_.PSIsContainer){'Dir'}else{'File'}; SizeMB = [math]::Round($size/1MB,2) }
  } | Format-Table -AutoSize | Out-String -Width 200
}

Write-Output "=== CodeArts_Agent 内部 (C盘) ==="
$ca = "C:\Users\Administrator\.codeartsdoer\CodeArts_Agent"
Get-ChildItem $ca -Force | Select-Object Name, @{N='Type';E={if($_.PSIsContainer){'Dir'}else{'File'}}}, @{N='SizeMB';E={if(!$_.PSIsContainer){[math]::Round($_.Length/1MB,2)}}} | Format-Table -AutoSize | Out-String -Width 200

Write-Output "=== codearts-data 内部 (C盘) ==="
$cd = "C:\Users\Administrator\.codeartsdoer\codearts-data"
Get-ChildItem $cd -Force | Select-Object Name, @{N='Type';E={if($_.PSIsContainer){'Dir'}else{'File'}}}, @{N='SizeMB';E={if(!$_.PSIsContainer){[math]::Round($_.Length/1MB,2)}}} | Format-Table -AutoSize | Out-String -Width 200

Write-Output "=== cache 内部 (C盘) ==="
$cc = "C:\Users\Administrator\.codeartsdoer\cache"
Get-ChildItem $cc -Force | Select-Object Name, @{N='Type';E={if($_.PSIsContainer){'Dir'}else{'File'}}} | Format-Table -AutoSize | Out-String -Width 200

Write-Output "=== memory 内部 (C盘) ==="
$mem = "C:\Users\Administrator\.codeartsdoer\memory"
Get-ChildItem $mem -Force | Select-Object Name, @{N='Type';E={if($_.PSIsContainer){'Dir'}else{'File'}}} | Format-Table -AutoSize | Out-String -Width 200
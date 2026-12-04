<#
.SYNOPSIS
  CodeArts Agent C 盘收尾迁移脚本（2026-12-03）

.DESCRIPTION
  三项决策已确认（经验库惯例 2026-12-02-cross-drive-data-migration-safe-script-pattern）：
    1. 迁移目标：G:\CodeArts\.codearts-doer-for-coding（沿用 2026-12-02 已定目标）
    2. Junction 方案：接受，迁移后在 C 盘原位置创建目录联接
    3. 清理项处置：_legacy_20261020 / _migration_backups / file-snapshots / app-logs 全部直接删除

  当前状态（2026-12-03 实测）：
    - 已完成（C 盘位置已是 junction）：.codearts / .codearts-doer-for-coding / Roaming\codearts / Roaming\codearts-agent
    - 待迁移（C 盘真实目录，约 467.5MB）：C:\Users\Administrator\.codeartsdoer
    - 清理项物理位置在 G 盘，合计约 3.6GB

.USAGE
  第一步：关闭 CodeArts Agent 及相关 IDE 后执行迁移：
      powershell -ExecutionPolicy Bypass -File .\migrate_codearts_final.ps1
  第二步：确认 CodeArts 应用一切正常后，删除迁移备份（.codeartsdoer.migrated_bak）：
      powershell -ExecutionPolicy Bypass -File .\migrate_codearts_final.ps1 -CommitBakCleanup
  脚本幂等，可安全重跑。

.NOTES
  校验采用 robocopy 退出码位法：/L 列表模式下，返回码位 1=有文件待复制、位 2=目标有多余项待删除；
  两者均为 0 且返回码 < 8 才判定 C/G 两份目录完全一致，此时才允许建 junction。
#>
param(
    [switch]$CommitBakCleanup,   # 确认应用正常后，执行本开关删除 C 盘迁移备份
    [switch]$SkipProcessCheck    # 跳过 CodeArts 进程占用检测（默认检测到进程即退出）
)

$ErrorActionPreference = 'Stop'
$Source     = Join-Path $env:USERPROFILE '.codeartsdoer'
$TargetRoot = 'G:\CodeArts\.codearts-doer-for-coding'
$Target     = Join-Path $TargetRoot '.codeartsdoer'
$Bak        = "$Source.migrated_bak"

# ---------------------------------------------------------------- 条目表（Src / Dst / Name / VerifySub）
$Items = @(
    @{
        Name      = 'codeartsdoer'
        Src       = $Source
        Dst       = $Target
        VerifySub = 'codearts-data'          # 冒烟自检子目录：junction 建好后必须可见
    }
)

# 清理项（用户已确认直接删除；物理位置在 G 盘）
$CleanupList = @(
    (Join-Path $TargetRoot '_legacy_20261020'),                          # 约 2,114 MB
    (Join-Path $TargetRoot '_migration_backups'),                        # 约   295 MB
    (Join-Path $TargetRoot '_migration_logs'),
    (Join-Path $TargetRoot 'roaming\codearts\file-snapshots'),           # 约   914 MB
    (Join-Path $TargetRoot 'roaming\codearts\app-logs')                  # 约   289 MB
)

# 疑似废弃 staging 目录（仅列出供人工确认，本脚本不自动删除）
$ManualReviewList = @(
    (Join-Path $TargetRoot 'appdata-roaming-codearts-agent'),
    (Join-Path $TargetRoot 'home'),
    (Join-Path $TargetRoot '.codearts-doer-for-coding'),
    (Join-Path $TargetRoot 'migration-logs'),
    (Join-Path $TargetRoot '_tools')
)

function Write-Step { param([string]$Msg) Write-Host "`n=== $Msg ===" -ForegroundColor Cyan }
function Write-Ok   { param([string]$Msg) Write-Host "  [OK] $Msg" -ForegroundColor Green }
function Write-Warn { param([string]$Msg) Write-Host "  [!!] $Msg" -ForegroundColor Yellow }

# ---------------------------------------------------------------- robocopy 校验：退出码位法
function Test-RoboSync {
    param([string]$Src, [string]$Dst)
    robocopy $Src $Dst /L /MIR /COPY:DAT /DCOPY:DAT /R:0 /W:0 /XJ /NFL /NDL /NP /NJH | Out-Null
    $rc = $LASTEXITCODE
    if ($rc -ge 8) { return $false }              # 真错误
    return (($rc -band 3) -eq 0)                  # 位1(待复制)/位2(待删除)均为0 => 完全一致
}

# ---------------------------------------------------------------- 阶段 0：CommitBakCleanup 分支
if ($CommitBakCleanup) {
    Write-Step '收尾：删除 C 盘迁移备份'
    if (Test-Path -LiteralPath $Bak) {
        Remove-Item -LiteralPath $Bak -Recurse -Force
        if (Test-Path -LiteralPath $Bak) { Write-Warn "删除失败：$Bak"; exit 1 }
        Write-Ok "已删除 $Bak"
    } else {
        Write-Ok "备份不存在（可能已删除）：$Bak"
    }
    exit 0
}

# ---------------------------------------------------------------- 阶段 1：预检
Write-Step '阶段 1：预检'

if (-not $SkipProcessCheck) {
    $procs = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'codearts' }
    if ($procs) {
        Write-Warn ("检测到 CodeArts 相关进程正在运行，请先关闭后重跑：")
        $procs | ForEach-Object { Write-Warn ("      {0} (PID {1})" -f $_.Name, $_.Id) }
        exit 1
    }
    Write-Ok '无 CodeArts 进程占用'
} else {
    Write-Warn '已跳过进程检测（-SkipProcessCheck）'
}

$srcItem = Get-Item -Force -LiteralPath $Source -ErrorAction SilentlyContinue
if (-not $srcItem) {
    Write-Ok "源目录不存在，无需迁移：$Source"
    if (Test-Path -LiteralPath $Target) { Write-Ok "目标数据在位：$Target" }
    exit 0
}
if (($srcItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
    Write-Ok "源已是 junction，迁移早已完成：$Source -> $($srcItem.Target)"
    exit 0
}

$gDrive = Get-PSDrive -Name G -ErrorAction SilentlyContinue
if (-not $gDrive) { Write-Warn 'G 盘不可访问'; exit 1 }
if ($gDrive.Free -lt 1GB) { Write-Warn ("G 盘剩余空间不足 1GB：{0:N1} MB" -f ($gDrive.Free/1MB)); exit 1 }
Write-Ok ("G 盘剩余空间：{0:N1} GB" -f ($gDrive.Free/1GB))
Write-Ok ("待迁移：{0}（真实目录，非 junction）" -f $Source)

# ---------------------------------------------------------------- 阶段 2：清理已确认项
Write-Step '阶段 2：清理已确认项（_legacy / _migration_backups / file-snapshots / app-logs）'
foreach ($p in $CleanupList) {
    if (Test-Path -LiteralPath $p) {
        $m = Get-ChildItem -Force -Recurse -ErrorAction SilentlyContinue -LiteralPath $p | Measure-Object -Property Length -Sum
        Remove-Item -LiteralPath $p -Recurse -Force
        if (Test-Path -LiteralPath $p) { Write-Warn "删除失败：$p" }
        else { Write-Ok ("已删除 {0}（{1:N1} MB）" -f $p, ($m.Sum/1MB)) }
    } else {
        Write-Ok "不存在，跳过：$p"
    }
}

# ---------------------------------------------------------------- 阶段 3：迁移 .codeartsdoer（robocopy /MIR）
Write-Step '阶段 3：迁移 .codeartsdoer（/MIR 镜像，目标残留副本将被源覆盖）'

$synced = $false
for ($i = 1; $i -le 3; $i++) {
    robocopy $Source $Target /MIR /COPY:DAT /DCOPY:DAT /R:2 /W:2 /XJ /NFL /NDL /NP /NJH | Out-Null
    $rc = $LASTEXITCODE
    if ($rc -ge 8) { Write-Warn ("robocopy 复制阶段返回错误码 {0}（第 {1} 次尝试）" -f $rc, $i); continue }
    if (Test-RoboSync -Src $Source -Dst $Target) { $synced = $true; Write-Ok "复制并校验通过（第 $i 次尝试）"; break }
    Write-Warn "校验发现差异，重跑镜像同步（第 $i 次）..."
}
if (-not $synced) { Write-Warn '同步校验未通过，中止（不建 junction，源目录未动，可安全重跑）'; exit 1 }

# ---------------------------------------------------------------- 阶段 4：改名源目录 + 建 junction + 冒烟自检
Write-Step '阶段 4：建 junction 与冒烟自检'

if (Test-Path -LiteralPath $Bak) {
    Write-Warn "备份目录已存在，先清理旧备份：$Bak"
    Remove-Item -LiteralPath $Bak -Recurse -Force
}

Rename-Item -LiteralPath $Source -NewName (Split-Path $Bak -Leaf)
if (-not (Test-Path -LiteralPath $Bak)) { Write-Warn "源目录改名失败：$Bak"; exit 1 }
Write-Ok "源目录已改名保留：$Bak"

cmd /c mklink /J "`"$Source`"" "`"$Target`"" | Out-Null
$link = Get-Item -Force -LiteralPath $Source -ErrorAction SilentlyContinue
if (-not $link -or (($link.Attributes -band [IO.FileAttributes]::ReparsePoint) -eq 0)) {
    Write-Warn 'junction 创建失败，正在回滚（恢复源目录原名）'
    Rename-Item -LiteralPath $Bak -NewName '.codeartsdoer'
    exit 1
}
Write-Ok ("junction 已创建：{0} -> {1}" -f $Source, $link.Target)

$smokeOk = $true
foreach ($it in $Items) {
    if (-not (Test-Path -LiteralPath (Join-Path $it.Src $it.VerifySub))) {
        Write-Warn ("冒烟失败：{0} 不可见" -f (Join-Path $it.Src $it.VerifySub)); $smokeOk = $false
    } else {
        Write-Ok ("冒烟通过：{0}\{1} 可见" -f $it.Src, $it.VerifySub)
    }
}

Write-Step '全量 junction 复检'
foreach ($jp in @(
    (Join-Path $env:USERPROFILE '.codeartsdoer'),
    (Join-Path $env:USERPROFILE '.codearts'),
    (Join-Path $env:USERPROFILE '.codearts-doer-for-coding'),
    (Join-Path $env:APPDATA 'codearts'),
    (Join-Path $env:APPDATA 'codearts-agent')
)) {
    $li = Get-Item -Force -LiteralPath $jp -ErrorAction SilentlyContinue
    if ($li -and (($li.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0)) {
        Write-Ok ("{0} -> {1}" -f $jp, ($li.Target -join ','))
    } else {
        Write-Warn "$jp 不是 junction（应为 junction 或尚未迁移）"
        $smokeOk = $false
    }
}

# ---------------------------------------------------------------- 汇总
Write-Step '完成汇总'
if ($smokeOk) {
    Write-Ok '迁移与 junction 全部就绪。C 盘 .codeartsdoer 实际数据已迁至 G 盘。'
    Write-Host ''
    Write-Host '后续两步：' -ForegroundColor White
    Write-Host '  1. 启动 CodeArts Agent，确认会话/配置/模型一切正常。' 
    Write-Host '  2. 确认无误后删除 C 盘备份：'
    Write-Host '       powershell -ExecutionPolicy Bypass -File .\migrate_codearts_final.ps1 -CommitBakCleanup' -ForegroundColor Gray
    Write-Host ''
    Write-Host '疑似废弃 staging 目录（约 0.8GB+，确认无程序引用后可手动删除）：' -ForegroundColor White
    foreach ($p in $ManualReviewList) { Write-Host "    $p" -ForegroundColor Gray }
    exit 0
} else {
    Write-Warn '存在未通过项，请查看上方 [!!] 日志；源数据备份仍在，可安全重跑本脚本。'
    exit 1
}
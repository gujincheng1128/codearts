# migrate-codearts.ps1
# Migrate CodeArts Agent data from C: to G:\CodeArts\.codearts-doer-for-coding
# Strategy: recursive per-file copy + delete source; junction a subdir once it is
# fully migrated; locked files stay in place and are reported; reparse points kept.

$ErrorActionPreference = 'Continue'
$TargetRoot = 'G:\CodeArts\.codearts-doer-for-coding'
New-Item -ItemType Directory -Force -Path $TargetRoot | Out-Null

$script:MigratedFiles = 0L
$script:MigratedBytes = 0L
$script:Locked  = New-Object System.Collections.Generic.List[string]
$script:Junctions = New-Object System.Collections.Generic.List[string]
$script:SkippedLinks = New-Object System.Collections.Generic.List[string]

# Paths to skip entirely (locked kernel binary, must stay on C:)
$Exclusions = @(
    'C:\Users\Administrator\.codeartsdoer\CodeArts_Agent'
)

function Test-RealDir([string]$p) {
    try {
        $i = Get-Item -LiteralPath $p -Force -ErrorAction Stop
        return ($i.PSIsContainer -and -not ($i.Attributes -band [IO.FileAttributes]::ReparsePoint))
    } catch { return $false }
}

function Migrate-Dir([string]$src, [string]$dst) {
    # Returns $true when $src was fully migrated (path is now a junction or gone)
    if (-not (Test-RealDir $src)) { return $false }
    if ($Exclusions -contains $src) { return $false }

    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    $allGone = $true

    foreach ($child in (Get-ChildItem -LiteralPath $src -Force -ErrorAction SilentlyContinue)) {
        $cpath = $child.FullName
        if ($Exclusions -contains $cpath) { $allGone = $false; continue }

        if ($child.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            # Keep existing links as-is
            $script:SkippedLinks.Add("$cpath -> $($child.Target)")
            $allGone = $false
            continue
        }

        if ($child.PSIsContainer) {
            $done = Migrate-Dir $cpath (Join-Path $dst $child.Name)
            if (-not $done) { $allGone = $false }
        } else {
            $gpath = Join-Path $dst $child.Name
            try {
                Copy-Item -LiteralPath $cpath -Destination $gpath -Force -ErrorAction Stop
                Remove-Item -LiteralPath $cpath -Force -ErrorAction Stop
                $script:MigratedFiles++
                $script:MigratedBytes += $child.Length
            } catch {
                # Copy or delete failed (locked) -> remove partial copy on G, keep file on C
                if (Test-Path -LiteralPath $gpath) {
                    Remove-Item -LiteralPath $gpath -Force -ErrorAction SilentlyContinue
                }
                $script:Locked.Add($cpath)
                $allGone = $false
            }
        }
    }

    if ($allGone) {
        try {
            Remove-Item -LiteralPath $src -Force -ErrorAction Stop
            New-Item -ItemType Junction -Path $src -Value $dst -ErrorAction Stop | Out-Null
            $script:Junctions.Add("$src -> $dst")
            return $true
        } catch {
            $script:Locked.Add("$src [dir removal or junction creation failed]")
            return $false
        }
    }
    return $false
}

# ============ Migration plan ============
$Plan = @(
    @{ Src = 'C:\Users\Administrator\.codearts';                 Dst = "$TargetRoot\.codearts" },
    @{ Src = 'C:\Users\Administrator\.codeartsdoer';             Dst = "$TargetRoot\.codeartsdoer" },
    @{ Src = 'C:\Users\Administrator\.codearts-doer-for-coding'; Dst = "$TargetRoot\.codearts-doer-for-coding" },
    @{ Src = 'C:\Users\Administrator\AppData\Roaming\codearts';       Dst = "$TargetRoot\appdata-roaming-codearts" },
    @{ Src = 'C:\Users\Administrator\AppData\Roaming\codearts-agent'; Dst = "$TargetRoot\appdata-roaming-codearts-agent" }
)

foreach ($item in $Plan) {
    Write-Host ">>> MIGRATING: $($item.Src)"
    Migrate-Dir $item.Src $item.Dst | Out-Null
}

# ============ Cleanup: G-side logs older than 7 days ============
$cleanBefore = (Get-Date).AddDays(-7)
$freedClean = 0L
foreach ($logDir in @("$TargetRoot\.codeartsdoer\codearts-data\log", "$TargetRoot\appdata-roaming-codearts-agent\logs")) {
    if (Test-Path -LiteralPath $logDir) {
        Get-ChildItem -LiteralPath $logDir -Recurse -File -Force -ErrorAction SilentlyContinue |
            Where-Object { $_.LastWriteTime -lt $cleanBefore } |
            ForEach-Object { $freedClean += $_.Length; Remove-Item -LiteralPath $_.FullName -Force -ErrorAction SilentlyContinue }
    }
}

# ============ Summary (also written to report file) ============
$lines = [System.Collections.Generic.List[string]]::new()
$lines.Add("")
$lines.Add("===== MIGRATION SUMMARY =====")
$lines.Add("Migrated files : $($script:MigratedFiles)")
$lines.Add("Migrated size  : $([math]::Round($script:MigratedBytes/1MB,2)) MB")
$lines.Add("Log cleaned    : $([math]::Round($freedClean/1MB,2)) MB (logs older than 7 days)")
$lines.Add("")
$lines.Add("--- Junctions created ($($script:Junctions.Count)) ---")
$script:Junctions | ForEach-Object { $lines.Add("  $_") }
$lines.Add("")
$lines.Add("--- Existing links kept ($($script:SkippedLinks.Count)) ---")
$script:SkippedLinks | ForEach-Object { $lines.Add("  $_") }
$lines.Add("")
$lines.Add("--- Locked/skipped items ($($script:Locked.Count)) ---")
$script:Locked | ForEach-Object { $lines.Add("  $_") }

$lines | Out-File -FilePath "G:\CodeArts\gz\migration-report.txt" -Encoding UTF8
$lines | ForEach-Object { Write-Host $_ }

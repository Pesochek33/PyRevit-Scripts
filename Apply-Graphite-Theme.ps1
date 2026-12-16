param(
    [Parameter(Mandatory = $true)]
    [string]$ExtensionRoot
)

$ErrorActionPreference = 'Stop'
$ExtensionRoot = (Resolve-Path -LiteralPath $ExtensionRoot).Path
$TabRoot = Join-Path $ExtensionRoot 'QoL Tools.Tab'
$LibRoot = Join-Path $ExtensionRoot 'lib'
$SourceModule = Join-Path $PSScriptRoot 'lib\qol_ui_graphite.py'

if (!(Test-Path -LiteralPath $TabRoot -PathType Container)) {
    throw "Could not find 'QoL Tools.Tab' under: $ExtensionRoot"
}
if (!(Test-Path -LiteralPath $LibRoot -PathType Container)) {
    throw "Could not find 'lib' under: $ExtensionRoot"
}
if (!(Test-Path -LiteralPath $SourceModule -PathType Leaf)) {
    throw "Package is missing: $SourceModule"
}

$BackupRoot = Join-Path $env:LOCALAPPDATA ('QoLTools\Backups\GraphiteTheme_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff'))
New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null

# Install the shared graphite style adapter. The existing qol_ui.py remains intact.
$DestinationModule = Join-Path $LibRoot 'qol_ui_graphite.py'
if (Test-Path -LiteralPath $DestinationModule -PathType Leaf) {
    Copy-Item -LiteralPath $DestinationModule -Destination (Join-Path $BackupRoot 'qol_ui_graphite.py') -Force
}
Copy-Item -LiteralPath $SourceModule -Destination $DestinationModule -Force

$SearchRoots = @($TabRoot, $LibRoot)
$Changed = New-Object System.Collections.Generic.List[string]
$Skipped = New-Object System.Collections.Generic.List[string]
$Files = foreach ($Root in $SearchRoots) {
    Get-ChildItem -LiteralPath $Root -Filter '*.py' -File -Recurse
}

foreach ($File in $Files) {
    if ($File.FullName -eq $DestinationModule) { continue }
    $Content = [System.IO.File]::ReadAllText($File.FullName)
    if ($Content -notmatch '(?m)^\s*import\s+qol_ui\s*$') { continue }
    if ($Content -match '(?m)^\s*import\s+qol_ui_graphite\s*$') {
        $Skipped.Add($File.FullName)
        continue
    }

    $Relative = $File.FullName.Substring($ExtensionRoot.Length).TrimStart('\')
    $BackupPath = Join-Path $BackupRoot $Relative
    $BackupParent = Split-Path -Parent $BackupPath
    New-Item -ItemType Directory -Path $BackupParent -Force | Out-Null
    Copy-Item -LiteralPath $File.FullName -Destination $BackupPath -Force

    $ImportEvaluator = [System.Text.RegularExpressions.MatchEvaluator]{
        param($Match)
        $Indent = $Match.Groups[1].Value
        return ($Indent + 'import qol_ui' + [Environment]::NewLine +
                $Indent + 'import qol_ui_graphite')
    }
    $Updated = [regex]::Replace(
        $Content,
        '(?m)^([ \t]*)import[ \t]+qol_ui[ \t]*$',
        $ImportEvaluator,
        1
    )

    # The Link Manager also draws a tiny state-image border manually. Match
    # that outline to the shared border color instead of a hard-coded gray.
    if ($File.Name -eq 'script.py' -and $Relative -like '*Link Manager V2.pushbutton*') {
        $Updated = $Updated.Replace(
            'Pen(Color.FromArgb(70, 70, 70), 1.0)',
            'Pen(qol_ui.color("border"), 1.0)'
        )
    }

    [System.IO.File]::WriteAllText($File.FullName, $Updated, (New-Object System.Text.UTF8Encoding($false)))
    $Changed.Add($Relative)
}

Write-Host ''
Write-Host 'QoL Graphite theme adapter installed.' -ForegroundColor Green
Write-Host ('Extension: ' + $ExtensionRoot)
Write-Host ('Backup:    ' + $BackupRoot)
Write-Host ''
Write-Host 'Files updated with shared graphite theme import:' -ForegroundColor Cyan
if ($Changed.Count -eq 0) { Write-Host '  (No eligible scripts needed modification.)' }
foreach ($Item in $Changed) { Write-Host ('  + ' + $Item) }
if ($Skipped.Count -gt 0) {
    Write-Host ''
    Write-Host 'Already configured:' -ForegroundColor Gray
    foreach ($Item in $Skipped) { Write-Host ('  = ' + $Item) }
}
Write-Host ''
Write-Host 'No GitHub changes were made. Review with: git diff' -ForegroundColor Yellow

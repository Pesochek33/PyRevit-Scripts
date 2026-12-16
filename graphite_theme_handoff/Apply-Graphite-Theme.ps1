#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$ExtensionRoot
)

$ErrorActionPreference = 'Stop'

# This installer relies on $PSScriptRoot, so it must be launched as a .ps1
# file with -File (or with the call operator), not pasted into the console.
if ([string]::IsNullOrWhiteSpace($PSScriptRoot)) {
    throw @'
This installer was pasted into the PowerShell console instead of being run as a .ps1 file.
Extract the ZIP, then run:
  & "<extracted-folder>\graphite_theme_handoff\Apply-Graphite-Theme.ps1" -ExtensionRoot "D:\pyRevitExtensions\PyRevit-Scripts.extension"
'@
}

$InstallerFolder = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$ExtensionRoot = (Resolve-Path -LiteralPath $ExtensionRoot).Path
$TabRoot = Join-Path $ExtensionRoot 'QoL Tools.Tab'
$LibRoot = Join-Path $ExtensionRoot 'lib'
$SourceModule = Join-Path $InstallerFolder 'lib\qol_ui_graphite.py'

if (!(Test-Path -LiteralPath $TabRoot -PathType Container)) {
    throw "Could not find 'QoL Tools.Tab' under extension root: $ExtensionRoot"
}
if (!(Test-Path -LiteralPath $LibRoot -PathType Container)) {
    throw "Could not find 'lib' under extension root: $ExtensionRoot"
}
if (!(Test-Path -LiteralPath $SourceModule -PathType Leaf)) {
    throw "Package module is missing: $SourceModule. Extract the complete ZIP before running the installer."
}

$SearchRoots = @($TabRoot, $LibRoot)
$Files = @(
    foreach ($Root in $SearchRoots) {
        Get-ChildItem -LiteralPath $Root -Filter '*.py' -File -Recurse
    }
)

# Prepare the patch list before making any changes.
$PatchList = New-Object System.Collections.Generic.List[object]
$AlreadyConfigured = New-Object System.Collections.Generic.List[string]
foreach ($File in $Files) {
    if ($File.Name -eq 'qol_ui_graphite.py') { continue }
    $Content = [System.IO.File]::ReadAllText($File.FullName)
    if ($Content -notmatch '(?m)^[ \t]*import[ \t]+qol_ui[ \t]*$') { continue }
    if ($Content -match '(?m)^[ \t]*import[ \t]+qol_ui_graphite[ \t]*$') {
        $AlreadyConfigured.Add($File.FullName)
        continue
    }

    $Relative = $File.FullName.Substring($ExtensionRoot.Length).TrimStart('\')
    $Evaluator = [System.Text.RegularExpressions.MatchEvaluator]{
        param($Match)
        $Indent = $Match.Groups[1].Value
        return ($Indent + 'import qol_ui' + [Environment]::NewLine +
                $Indent + 'import qol_ui_graphite')
    }
    $Updated = [regex]::Replace(
        $Content,
        '(?m)^([ \t]*)import[ \t]+qol_ui[ \t]*$',
        $Evaluator,
        1
    )

    if ($File.Name -eq 'script.py' -and $Relative -like '*Link Manager V2.pushbutton*') {
        $Updated = $Updated.Replace(
            'Pen(Color.FromArgb(70, 70, 70), 1.0)',
            'Pen(qol_ui.color("border"), 1.0)'
        )
    }

    $PatchList.Add([pscustomobject]@{
        File = $File.FullName
        Relative = $Relative
        Original = $Content
        Updated = $Updated
    })
}

if ($PatchList.Count -eq 0 -and (Test-Path -LiteralPath (Join-Path $LibRoot 'qol_ui_graphite.py') -PathType Leaf)) {
    Write-Host 'The Graphite adapter is already installed and no eligible scripts need changes.' -ForegroundColor Yellow
    Write-Host ('Extension: ' + $ExtensionRoot)
    exit 0
}

$BackupRoot = Join-Path $env:LOCALAPPDATA ('QoLTools\Backups\GraphiteTheme_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff'))
New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
$Changed = New-Object System.Collections.Generic.List[string]
$DestinationModule = Join-Path $LibRoot 'qol_ui_graphite.py'
$ModuleBackup = Join-Path $BackupRoot 'lib\qol_ui_graphite.py'
$HadModule = Test-Path -LiteralPath $DestinationModule -PathType Leaf

try {
    if ($HadModule) {
        New-Item -ItemType Directory -Path (Split-Path -Parent $ModuleBackup) -Force | Out-Null
        Copy-Item -LiteralPath $DestinationModule -Destination $ModuleBackup -Force
    }

    foreach ($Patch in $PatchList) {
        $BackupPath = Join-Path $BackupRoot $Patch.Relative
        New-Item -ItemType Directory -Path (Split-Path -Parent $BackupPath) -Force | Out-Null
        Copy-Item -LiteralPath $Patch.File -Destination $BackupPath -Force
    }

    # Install module, then patch scripts. On any failure restore originals.
    Copy-Item -LiteralPath $SourceModule -Destination $DestinationModule -Force
    foreach ($Patch in $PatchList) {
        [System.IO.File]::WriteAllText(
            $Patch.File,
            $Patch.Updated,
            (New-Object System.Text.UTF8Encoding($false))
        )
        $Changed.Add($Patch.Relative)
    }
}
catch {
    Write-Host 'Installation failed. Restoring backed-up files...' -ForegroundColor Red
    foreach ($Patch in $PatchList) {
        $BackupPath = Join-Path $BackupRoot $Patch.Relative
        if (Test-Path -LiteralPath $BackupPath -PathType Leaf) {
            Copy-Item -LiteralPath $BackupPath -Destination $Patch.File -Force
        }
    }
    if ($HadModule -and (Test-Path -LiteralPath $ModuleBackup -PathType Leaf)) {
        Copy-Item -LiteralPath $ModuleBackup -Destination $DestinationModule -Force
    }
    elseif (Test-Path -LiteralPath $DestinationModule -PathType Leaf) {
        Remove-Item -LiteralPath $DestinationModule -Force
    }
    throw
}

Write-Host ''
Write-Host 'QoL Graphite theme adapter installed successfully.' -ForegroundColor Green
Write-Host ('Extension: ' + $ExtensionRoot)
Write-Host ('Backup:    ' + $BackupRoot)
Write-Host ''
Write-Host 'Scripts updated:' -ForegroundColor Cyan
if ($Changed.Count -eq 0) { Write-Host '  (No eligible scripts needed modification.)' }
foreach ($Item in $Changed) { Write-Host ('  + ' + $Item) }
if ($AlreadyConfigured.Count -gt 0) {
    Write-Host ''
    Write-Host 'Already configured:' -ForegroundColor Gray
    foreach ($Item in $AlreadyConfigured) { Write-Host ('  = ' + $Item) }
}
Write-Host ''
Write-Host 'No GitHub changes were made. Review with: git diff' -ForegroundColor Yellow

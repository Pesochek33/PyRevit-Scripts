#requires -Version 5.1
<#
QoL Tools - Public GitHub Updater

Downloads the latest public main branch from:
https://github.com/Pesochek33/PyRevit-Scripts

No GitHub account, personal access token, Git installation, or local Git
configuration is required. This updater manages only these folders in the
installed pyRevit extension:
  - QoL Tools.Tab
  - lib

Local changes inside those two folders are replaced by the repository version.
The script creates a backup before changing files and attempts to roll back
if installation fails.
#>

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Owner = 'Pesochek33'
$Repository = 'PyRevit-Scripts'
$Branch = 'main'
$ManagedFolders = @('QoL Tools.Tab', 'lib')

# This script lives in:
# QoL Tools.extension\QoL Tools.Tab\UPDATE.panel\Update QoL Tools.pushbutton
$ExtensionRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..'))
$WorkRoot = Join-Path $env:TEMP ('QoLToolsUpdate_' + [Guid]::NewGuid().ToString('N'))
$BackupRoot = Join-Path $env:LOCALAPPDATA ('QoLTools\Backups\Update_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff'))
$HadOriginal = @{}
$InstallStarted = $false
$ExitCode = 0

function Write-Info([string]$Message) {
    Write-Host $Message -ForegroundColor Cyan
}

function Restore-PreviousFiles {
    param(
        [string]$DestinationRoot,
        [string]$BackupDirectory,
        [hashtable]$OriginalState
    )

    foreach ($FolderName in $ManagedFolders) {
        $Destination = Join-Path $DestinationRoot $FolderName
        if (Test-Path -LiteralPath $Destination) {
            Remove-Item -LiteralPath $Destination -Recurse -Force
        }

        if ($OriginalState.ContainsKey($FolderName) -and $OriginalState[$FolderName]) {
            $Backup = Join-Path $BackupDirectory $FolderName
            if (Test-Path -LiteralPath $Backup -PathType Container) {
                Copy-Item -LiteralPath $Backup -Destination $Destination -Recurse -Force
            }
        }
    }
}

try {
    Write-Host '============================================================' -ForegroundColor Cyan
    Write-Host '                 QoL Tools - Public Updater' -ForegroundColor Cyan
    Write-Host '============================================================' -ForegroundColor Cyan
    Write-Host ('Extension folder: ' + $ExtensionRoot)
    Write-Host 'Authentication: public GitHub download (no token required)' -ForegroundColor Gray
    Write-Host ''

    if (!(Test-Path -LiteralPath (Join-Path $ExtensionRoot 'QoL Tools.Tab') -PathType Container)) {
        throw "Could not find 'QoL Tools.Tab' next to the expected extension root. Please reinstall QoL Tools or check the button location."
    }

    New-Item -ItemType Directory -Path $WorkRoot -Force | Out-Null
    $ZipPath = Join-Path $WorkRoot 'repository.zip'
    $ExtractPath = Join-Path $WorkRoot 'extracted'
    $DownloadUrl = "https://github.com/$Owner/$Repository/archive/refs/heads/$Branch.zip"

    Write-Info 'Downloading the latest public repository...'
    Invoke-WebRequest -Uri $DownloadUrl -OutFile $ZipPath -UseBasicParsing

    if (!(Test-Path -LiteralPath $ZipPath -PathType Leaf) -or (Get-Item -LiteralPath $ZipPath).Length -lt 1024) {
        throw 'The downloaded GitHub archive is missing or unexpectedly small.'
    }

    Write-Info 'Extracting and validating the repository...'
    Expand-Archive -LiteralPath $ZipPath -DestinationPath $ExtractPath -Force

    $RepoRoot = Get-ChildItem -LiteralPath $ExtractPath -Directory |
        Where-Object {
            (Test-Path -LiteralPath (Join-Path $_.FullName 'QoL Tools.Tab') -PathType Container) -and
            (Test-Path -LiteralPath (Join-Path $_.FullName 'lib') -PathType Container)
        } |
        Select-Object -First 1

    if (!$RepoRoot) {
        throw "The downloaded archive does not contain both required folders: 'QoL Tools.Tab' and 'lib'. No installed files have been changed."
    }

    foreach ($FolderName in $ManagedFolders) {
        $Source = Join-Path $RepoRoot.FullName $FolderName
        if (!(Test-Path -LiteralPath $Source -PathType Container)) {
            throw "Required repository folder '$FolderName' is missing."
        }
    }

    $RequiredButton = Join-Path $RepoRoot.FullName 'QoL Tools.Tab\UPDATE.panel\Update QoL Tools.pushbutton'
    foreach ($RequiredFile in @('bundle.yaml', 'script.py', 'icon.png', 'Update-QoL-Tools.ps1')) {
        if (!(Test-Path -LiteralPath (Join-Path $RequiredButton $RequiredFile) -PathType Leaf)) {
            throw "The downloaded repository is missing the updater component '$RequiredFile'. No installed files have been changed."
        }
    }

    # Back up all currently managed folders before modifying the installation.
    Write-Info 'Creating a backup of the current installation...'
    New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null

    foreach ($FolderName in $ManagedFolders) {
        $Destination = Join-Path $ExtensionRoot $FolderName
        $HadOriginal[$FolderName] = Test-Path -LiteralPath $Destination -PathType Container
        if ($HadOriginal[$FolderName]) {
            Copy-Item -LiteralPath $Destination -Destination (Join-Path $BackupRoot $FolderName) -Recurse -Force
        }
    }

    # Replace both managed folders. They are the complete extension payload;
    # root-level repository/developer files are intentionally not installed.
    $InstallStarted = $true
    Write-Info 'Installing the latest QoL Tools files...'

    foreach ($FolderName in $ManagedFolders) {
        $Destination = Join-Path $ExtensionRoot $FolderName
        if (Test-Path -LiteralPath $Destination) {
            Remove-Item -LiteralPath $Destination -Recurse -Force
        }
        Copy-Item -LiteralPath (Join-Path $RepoRoot.FullName $FolderName) -Destination $Destination -Recurse -Force
    }

    # Confirm that the button components are now present in the installed copy.
    $InstalledButton = Join-Path $ExtensionRoot 'QoL Tools.Tab\UPDATE.panel\Update QoL Tools.pushbutton'
    foreach ($RequiredFile in @('bundle.yaml', 'script.py', 'icon.png', 'Update-QoL-Tools.ps1')) {
        if (!(Test-Path -LiteralPath (Join-Path $InstalledButton $RequiredFile) -PathType Leaf)) {
            throw "Post-installation verification failed: '$RequiredFile' is missing."
        }
    }

    Write-Host ''
    Write-Host 'UPDATE COMPLETED SUCCESSFULLY' -ForegroundColor Green
    Write-Host ('Backup: ' + $BackupRoot)
    Write-Host 'The QoL Tools.Tab and lib folders now match the public main branch.'
    Write-Host 'Reload pyRevit (or restart Revit) to load the updated tools.'
}
catch {
    $ExitCode = 1
    Write-Host ''
    Write-Host ('UPDATE FAILED: ' + $_.Exception.Message) -ForegroundColor Red

    if ($InstallStarted) {
        Write-Host 'Attempting to restore the previous installation...' -ForegroundColor Yellow
        try {
            Restore-PreviousFiles -DestinationRoot $ExtensionRoot -BackupDirectory $BackupRoot -OriginalState $HadOriginal
            Write-Host 'Rollback completed.' -ForegroundColor Green
        }
        catch {
            Write-Host ('ROLLBACK ALSO FAILED: ' + $_.Exception.Message) -ForegroundColor Red
            Write-Host ('Please restore manually from: ' + $BackupRoot) -ForegroundColor Yellow
        }
    }
    elseif (Test-Path -LiteralPath $BackupRoot) {
        Write-Host ('No installed files were changed. Backup location: ' + $BackupRoot) -ForegroundColor Gray
    }
}
finally {
    if (Test-Path -LiteralPath $WorkRoot) {
        Remove-Item -LiteralPath $WorkRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}

Write-Host ''
if ($ExitCode -eq 0) {
    Read-Host 'Press Enter to close'
}
else {
    Read-Host 'Press Enter to close after reviewing the error'
}
exit $ExitCode

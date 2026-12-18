#requires -Version 5.1
<#
QoL Tools - Public GitHub Updater (stack-layout compatible)

Downloads the latest public main branch from:
https://github.com/Pesochek33/PyRevit-Scripts

No GitHub account, personal access token, Git installation, or local Git
configuration is required. This updater manages only these folders in the
installed pyRevit extension:
  - QoL Tools.Tab
  - lib

It supports both the older standalone button location and the newer
Update Actions.stack button location. Local changes inside the two managed
folders are replaced by the repository version. A backup is created before
installation, with rollback attempted if installation fails.
#>

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Owner = 'Pesochek33'
$Repository = 'PyRevit-Scripts'
$Branch = 'main'
$ManagedFolders = @('QoL Tools.Tab', 'lib')
# Sub-folders that are never deleted or overwritten. Revit keeps the font file
# in lib\fonts open while it runs, so replacing it fails with "Access denied".
# They are only copied from the repository when missing from the installation.
$PreservedItems = @{ 'lib' = @('fonts') }
$ButtonFolderName = 'Update QoL Tools.pushbutton'
$RequiredFiles = @('bundle.yaml', 'script.py', 'icon.png', 'Update-QoL-Tools.ps1')

# Find the extension root by walking upward from this script's current folder.
# This works whether the button is directly under UPDATE.panel or nested in a stack.
$ExtensionRoot = $null
$SearchFolder = $PSScriptRoot
while (![string]::IsNullOrWhiteSpace($SearchFolder)) {
    $TabCandidate = Join-Path $SearchFolder 'QoL Tools.Tab'
    if (Test-Path -LiteralPath $TabCandidate -PathType Container) {
        $ExtensionRoot = $SearchFolder
        break
    }

    $ParentFolder = Split-Path -Parent $SearchFolder
    if ([string]::IsNullOrWhiteSpace($ParentFolder) -or $ParentFolder -eq $SearchFolder) {
        break
    }
    $SearchFolder = $ParentFolder
}

$WorkRoot = Join-Path $env:TEMP ('QoLToolsUpdate_' + [Guid]::NewGuid().ToString('N'))
$BackupRoot = Join-Path $env:LOCALAPPDATA ('QoLTools\Backups\Update_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff'))
$HadOriginal = @{}
$InstallStarted = $false
$ExitCode = 0

function Write-Info([string]$Message) {
    Write-Host $Message -ForegroundColor Cyan
}

function Find-UpdaterButton([string]$TabRoot) {
    $UpdatePanel = Join-Path $TabRoot 'UPDATE.panel'
    if (!(Test-Path -LiteralPath $UpdatePanel -PathType Container)) {
        return $null
    }

    # Search recursively so both the old standalone layout and the current
    # Update Actions.stack layout are accepted.
    $Candidates = Get-ChildItem -LiteralPath $UpdatePanel -Directory -Recurse -ErrorAction Stop |
        Where-Object { $_.Name -eq $ButtonFolderName }

    foreach ($Candidate in $Candidates) {
        $Complete = $true
        foreach ($RequiredFile in $RequiredFiles) {
            if (!(Test-Path -LiteralPath (Join-Path $Candidate.FullName $RequiredFile) -PathType Leaf)) {
                $Complete = $false
                break
            }
        }
        if ($Complete) {
            return $Candidate.FullName
        }
    }

    return $null
}

function Get-PreservedItems([string]$FolderName) {
    if ($PreservedItems.ContainsKey($FolderName)) { return @($PreservedItems[$FolderName]) }
    return @()
}

# Removes everything inside a folder except the preserved items.
function Clear-ManagedFolder([string]$Path, [string[]]$Keep) {
    if (!(Test-Path -LiteralPath $Path -PathType Container)) { return }
    Get-ChildItem -LiteralPath $Path -Force |
        Where-Object { $Keep -notcontains $_.Name } |
        ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force }
}

# Copies a folder's contents. Preserved items are skipped (backup) or only
# copied when missing from the destination (install / restore).
function Copy-ManagedFolder([string]$Source, [string]$Destination, [string[]]$Preserved, [bool]$CopyPreservedIfMissing) {
    if (!(Test-Path -LiteralPath $Destination -PathType Container)) {
        New-Item -ItemType Directory -Path $Destination -Force | Out-Null
    }
    foreach ($Item in Get-ChildItem -LiteralPath $Source -Force) {
        if ($Preserved -contains $Item.Name) {
            if ($CopyPreservedIfMissing -and !(Test-Path -LiteralPath (Join-Path $Destination $Item.Name))) {
                Copy-Item -LiteralPath $Item.FullName -Destination $Destination -Recurse -Force
            }
            continue
        }
        Copy-Item -LiteralPath $Item.FullName -Destination $Destination -Recurse -Force
    }
}

function Restore-PreviousFiles {
    param(
        [string]$DestinationRoot,
        [string]$BackupDirectory,
        [hashtable]$OriginalState
    )

    foreach ($FolderName in $ManagedFolders) {
        $Destination = Join-Path $DestinationRoot $FolderName
        $Keep = Get-PreservedItems $FolderName
        Clear-ManagedFolder $Destination $Keep

        if ($OriginalState.ContainsKey($FolderName) -and $OriginalState[$FolderName]) {
            $Backup = Join-Path $BackupDirectory $FolderName
            if (Test-Path -LiteralPath $Backup -PathType Container) {
                Copy-ManagedFolder $Backup $Destination $Keep $false
            }
        }
    }
}

try {
    Write-Host '============================================================' -ForegroundColor Cyan
    Write-Host '                 QoL Tools - Public Updater' -ForegroundColor Cyan
    Write-Host '============================================================' -ForegroundColor Cyan
    Write-Host ('Updater location: ' + $PSScriptRoot)
    Write-Host ('Extension folder: ' + $(if ($ExtensionRoot) { $ExtensionRoot } else { '<not found>' }))
    Write-Host 'Authentication: public GitHub download (no token required)' -ForegroundColor Gray
    Write-Host ''

    if (!$ExtensionRoot) {
        throw "Could not locate the extension root. Starting from the updater folder, no parent directory containing 'QoL Tools.Tab' was found."
    }

    if (!(Test-Path -LiteralPath (Join-Path $ExtensionRoot 'QoL Tools.Tab') -PathType Container)) {
        throw "Could not find 'QoL Tools.Tab' in the detected extension root: $ExtensionRoot"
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
            throw "Required repository folder '$FolderName' is missing. No installed files have been changed."
        }
    }

    $SourceTab = Join-Path $RepoRoot.FullName 'QoL Tools.Tab'
    $SourceUpdaterButton = Find-UpdaterButton -TabRoot $SourceTab
    if (!$SourceUpdaterButton) {
        throw "The downloaded repository does not contain a complete '$ButtonFolderName' component under 'QoL Tools.Tab\UPDATE.panel'. Expected files: $($RequiredFiles -join ', '). No installed files have been changed."
    }

    Write-Info ('Updater component found: ' + $SourceUpdaterButton.Substring($SourceTab.Length).TrimStart('\'))

    # Back up all currently managed folders before modifying the installation.
    Write-Info 'Creating a backup of the current installation...'
    New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null

    foreach ($FolderName in $ManagedFolders) {
        $Destination = Join-Path $ExtensionRoot $FolderName
        $HadOriginal[$FolderName] = Test-Path -LiteralPath $Destination -PathType Container
        if ($HadOriginal[$FolderName]) {
            Copy-ManagedFolder $Destination (Join-Path $BackupRoot $FolderName) (Get-PreservedItems $FolderName) $false
        }
    }

    # Replace only the managed extension payload folders.
    $InstallStarted = $true
    Write-Info 'Installing the latest QoL Tools files...'

    foreach ($FolderName in $ManagedFolders) {
        $Destination = Join-Path $ExtensionRoot $FolderName
        $Keep = Get-PreservedItems $FolderName
        Clear-ManagedFolder $Destination $Keep
        Copy-ManagedFolder (Join-Path $RepoRoot.FullName $FolderName) $Destination $Keep $true
    }

    # Confirm the installed updater component exists at its repository-defined location.
    $InstalledTab = Join-Path $ExtensionRoot 'QoL Tools.Tab'
    $InstalledUpdaterButton = Find-UpdaterButton -TabRoot $InstalledTab
    if (!$InstalledUpdaterButton) {
        throw "Post-installation verification failed: the '$ButtonFolderName' component or one of its required files is missing."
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

# QoL Tools Public GitHub Updater
# No GitHub token is required. The repository is public.

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Owner = "Pesochek33"
$Repo = "PyRevit-Scripts"
$Branch = "main"
$ManagedFolders = @("QoL Tools.Tab", "lib")

# This script is located three levels below the extension root:
# QoL Tools.extension\QoL Tools.Tab\UPDATE.panel\Update QoL Tools.pushbutton
$ExtensionRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot "..\..\.."))
$WorkRoot = Join-Path $env:TEMP ("QoLToolsUpdate_" + [Guid]::NewGuid().ToString("N"))
$BackupRoot = Join-Path $env:LOCALAPPDATA ("QoLTools\Backups\" + (Get-Date -Format "yyyyMMdd_HHmmss"))

function Write-Info($Message) {
    Write-Host $Message -ForegroundColor Cyan
}

function Restore-PreviousFiles {
    param([string]$DestinationRoot, [string]$BackupDirectory, [hashtable]$HadOriginal)

    foreach ($FolderName in $ManagedFolders) {
        $Destination = Join-Path $DestinationRoot $FolderName
        if (Test-Path -LiteralPath $Destination) {
            Remove-Item -LiteralPath $Destination -Recurse -Force
        }

        if ($HadOriginal.ContainsKey($FolderName) -and $HadOriginal[$FolderName]) {
            $Backup = Join-Path $BackupDirectory $FolderName
            if (Test-Path -LiteralPath $Backup) {
                Copy-Item -LiteralPath $Backup -Destination $Destination -Recurse -Force
            }
        }
    }
}

try {
    Write-Host "============================================" -ForegroundColor Cyan
    Write-Host "          QoL Tools - Public Updater" -ForegroundColor Cyan
    Write-Host "============================================" -ForegroundColor Cyan
    Write-Host ("Extension folder: " + $ExtensionRoot)

    if (!(Test-Path -LiteralPath (Join-Path $ExtensionRoot "QoL Tools.Tab"))) {
        throw "Could not find QoL Tools.tab. Run the installer first or check the button location."
    }

    New-Item -ItemType Directory -Path $WorkRoot -Force | Out-Null
    $ZipPath = Join-Path $WorkRoot "repository.zip"
    $ExtractPath = Join-Path $WorkRoot "extracted"
    $DownloadUrl = "https://github.com/$Owner/$Repo/archive/refs/heads/$Branch.zip"

    Write-Info "Downloading the latest public repository..."
    Invoke-WebRequest -Uri $DownloadUrl -OutFile $ZipPath -UseBasicParsing

    Write-Info "Checking downloaded files..."
    Expand-Archive -LiteralPath $ZipPath -DestinationPath $ExtractPath -Force

    $RepoRoot = Get-ChildItem -LiteralPath $ExtractPath -Directory |
        Where-Object {
            (Test-Path -LiteralPath (Join-Path $_.FullName "QoL Tools.Tab")) -and
            (Test-Path -LiteralPath (Join-Path $_.FullName "lib"))
        } |
        Select-Object -First 1

    if (!$RepoRoot) {
        throw "The downloaded archive does not contain both QoL Tools.Tab and lib. No files were changed."
    }

    foreach ($FolderName in $ManagedFolders) {
        $Source = Join-Path $RepoRoot.FullName $FolderName
        if (!(Test-Path -LiteralPath $Source -PathType Container)) {
            throw "Required folder '$FolderName' is missing from the downloaded repository."
        }
    }

    # Back up all currently managed folders before changing anything.
    New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
    $HadOriginal = @{}

    foreach ($FolderName in $ManagedFolders) {
        $Destination = Join-Path $ExtensionRoot $FolderName
        $HadOriginal[$FolderName] = Test-Path -LiteralPath $Destination
        if ($HadOriginal[$FolderName]) {
            Copy-Item -LiteralPath $Destination -Destination (Join-Path $BackupRoot $FolderName) -Recurse -Force
        }
    }

    try {
        Write-Info "Installing repository files..."
        foreach ($FolderName in $ManagedFolders) {
            $Destination = Join-Path $ExtensionRoot $FolderName
            if (Test-Path -LiteralPath $Destination) {
                Remove-Item -LiteralPath $Destination -Recurse -Force
            }
            Copy-Item -LiteralPath (Join-Path $RepoRoot.FullName $FolderName) -Destination $Destination -Recurse -Force
        }
    }
    catch {
        Write-Host "Installation failed. Restoring the previous files..." -ForegroundColor Yellow
        Restore-PreviousFiles -DestinationRoot $ExtensionRoot -BackupDirectory $BackupRoot -HadOriginal $HadOriginal
        throw
    }

    Write-Host ""
    Write-Host "UPDATE COMPLETED SUCCESSFULLY" -ForegroundColor Green
    Write-Host ("Backup: " + $BackupRoot)
    Write-Host "The managed folders were synchronized with the public main branch."
    Write-Host "Reload pyRevit (or restart Revit) to load the updated tools."
}
catch {
    Write-Host ""
    Write-Host ("UPDATE FAILED: " + $_.Exception.Message) -ForegroundColor Red
    if (Test-Path -LiteralPath $BackupRoot) {
        Write-Host ("Backup available at: " + $BackupRoot) -ForegroundColor Yellow
    }
}
finally {
    if (Test-Path -LiteralPath $WorkRoot) {
        Remove-Item -LiteralPath $WorkRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
    Read-Host "Press Enter to close"
}

# QoL Tools one-time installer
# Downloads the public main branch. No GitHub token or Git installation is required.

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$ExitCode = 0
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Owner = "Pesochek33"
$Repo = "PyRevit-Scripts"
$Branch = "main"
$ManagedFolders = @("QoL Tools.Tab", "lib")
$DefaultExtensionRoot = Join-Path (Join-Path $env:APPDATA "pyRevit\Extensions") "QoL Tools.extension"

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

$WorkRoot = Join-Path $env:TEMP ("QoLToolsInstall_" + [Guid]::NewGuid().ToString("N"))
$BackupRoot = Join-Path $env:LOCALAPPDATA ("QoLTools\Backups\Install_" + (Get-Date -Format "yyyyMMdd_HHmmss"))

try {
    Write-Host "============================================" -ForegroundColor Cyan
    Write-Host "             QoL Tools Installer" -ForegroundColor Cyan
    Write-Host "============================================" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Default installation folder:"
    Write-Host $DefaultExtensionRoot -ForegroundColor Yellow
    Write-Host ""
    $EnteredPath = Read-Host "Press Enter to use the default, or enter a custom pyRevit extension folder"
    if ([string]::IsNullOrWhiteSpace($EnteredPath)) {
        $ExtensionRoot = $DefaultExtensionRoot
    }
    else {
        $ExtensionRoot = [Environment]::ExpandEnvironmentVariables($EnteredPath.Trim().Trim('"'))
    }

    $ExtensionRoot = [System.IO.Path]::GetFullPath($ExtensionRoot)
    if (![System.IO.Path]::GetFileName($ExtensionRoot).EndsWith(".extension", [StringComparison]::OrdinalIgnoreCase)) {
        Write-Host ""
        Write-Host "The selected folder does not end in .extension." -ForegroundColor Yellow
        $Continue = Read-Host "Continue anyway? Type YES to confirm"
        if ($Continue -cne "YES") {
            throw "Installation cancelled."
        }
    }

    Write-Host ""
    Write-Host "Installation target: $ExtensionRoot"
    $Confirm = Read-Host "Type INSTALL to continue"
    if ($Confirm -cne "INSTALL") {
        throw "Installation cancelled."
    }

    New-Item -ItemType Directory -Path $WorkRoot -Force | Out-Null
    $ZipPath = Join-Path $WorkRoot "repository.zip"
    $ExtractPath = Join-Path $WorkRoot "extracted"
    $DownloadUrl = "https://github.com/$Owner/$Repo/archive/refs/heads/$Branch.zip"

    Write-Host ""
    Write-Host "Downloading public GitHub repository..."
    Invoke-WebRequest -Uri $DownloadUrl -OutFile $ZipPath -UseBasicParsing

    Write-Host "Validating archive..."
    Expand-Archive -LiteralPath $ZipPath -DestinationPath $ExtractPath -Force

    $RepoRoot = Get-ChildItem -LiteralPath $ExtractPath -Directory |
        Where-Object {
            (Test-Path -LiteralPath (Join-Path $_.FullName "QoL Tools.Tab")) -and
            (Test-Path -LiteralPath (Join-Path $_.FullName "lib"))
        } |
        Select-Object -First 1

    if (!$RepoRoot) {
        throw "The public repository archive does not contain both QoL Tools.Tab and lib."
    }

    foreach ($FolderName in $ManagedFolders) {
        if (!(Test-Path -LiteralPath (Join-Path $RepoRoot.FullName $FolderName) -PathType Container)) {
            throw "Required repository folder '$FolderName' is missing."
        }
    }

    New-Item -ItemType Directory -Path $ExtensionRoot -Force | Out-Null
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
        Write-Host "Installing QoL Tools..."
        foreach ($FolderName in $ManagedFolders) {
            $Destination = Join-Path $ExtensionRoot $FolderName
            if (Test-Path -LiteralPath $Destination) {
                Remove-Item -LiteralPath $Destination -Recurse -Force
            }
            Copy-Item -LiteralPath (Join-Path $RepoRoot.FullName $FolderName) -Destination $Destination -Recurse -Force
        }
    }
    catch {
        Write-Host "Installation failed. Restoring previous files..." -ForegroundColor Yellow
        Restore-PreviousFiles -DestinationRoot $ExtensionRoot -BackupDirectory $BackupRoot -HadOriginal $HadOriginal
        throw
    }

    Write-Host ""
    Write-Host "INSTALLATION COMPLETED SUCCESSFULLY" -ForegroundColor Green
    Write-Host "Installed in: $ExtensionRoot"
    if (Test-Path -LiteralPath $BackupRoot) {
        Write-Host "Backup of previous managed folders: $BackupRoot"
    }
    Write-Host ""
    Write-Host "Next steps:"
    Write-Host "1. Open or return to Revit."
    Write-Host "2. Use pyRevit > Reload."
    Write-Host "3. Open the QoL Tools tab."
    Write-Host "4. Use UPDATE > Update QoL Tools whenever you want the latest version."
    Write-Host ""
    Write-Host "If you chose a custom folder, make sure that folder is already registered as a pyRevit extension path."
}
catch {
    Write-Host ""
    Write-Host ("INSTALLATION FAILED: " + $_.Exception.Message) -ForegroundColor Red
    if (Test-Path -LiteralPath $BackupRoot) {
        Write-Host ("Backup may be available at: " + $BackupRoot) -ForegroundColor Yellow
    }
    $ExitCode = 1
}
finally {
    if (Test-Path -LiteralPath $WorkRoot) {
        Remove-Item -LiteralPath $WorkRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}

exit $ExitCode

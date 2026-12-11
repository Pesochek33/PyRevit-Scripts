# QoL Tools GitHub Updater
# Paste your dedicated fine-grained token (Contents: Read-only) below.
# Do NOT commit this configured file to a public repository.
$GitHubToken = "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"

$ErrorActionPreference = "Stop"
$Owner = "Pesochek33"
$Repo = "PyRevit-Scripts"
$Branch = "main"
$ExtensionRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot "..\..\.."))
$WorkRoot = Join-Path $env:TEMP ("QoLToolsUpdate_" + [Guid]::NewGuid().ToString("N"))
$BackupRoot = Join-Path $env:LOCALAPPDATA ("QoLTools\Backups\" + (Get-Date -Format "yyyyMMdd_HHmmss"))

try {
    Write-Host "============================================" -ForegroundColor Cyan
    Write-Host "          QoL Tools - Ribbon Updater" -ForegroundColor Cyan
    Write-Host "============================================" -ForegroundColor Cyan
    Write-Host "Extension folder: $ExtensionRoot"

    if ([string]::IsNullOrWhiteSpace($GitHubToken) -or $GitHubToken -eq "PASTE_YOUR_READ_ONLY_GITHUB_TOKEN_HERE") {
        throw "Token not configured. Edit Update-QoL-Tools.ps1 and paste your read-only token into `$GitHubToken."
    }
    if (!(Test-Path (Join-Path $ExtensionRoot "QoL Tools.tab"))) {
        throw "Could not find QoL Tools.tab. Check the button installation location."
    }

    New-Item -ItemType Directory -Path $WorkRoot -Force | Out-Null
    $ZipPath = Join-Path $WorkRoot "repo.zip"
    $Headers = @{
        Authorization = "Bearer $GitHubToken"
        Accept = "application/vnd.github+json"
        "X-GitHub-Api-Version" = "2022-11-28"
        "User-Agent" = "QoL-Tools-pyRevit-Updater"
    }
    $Url = "https://api.github.com/repos/$Owner/$Repo/zipball/$Branch"
    Write-Host "Downloading latest GitHub version..."
    Invoke-WebRequest -Uri $Url -Headers $Headers -OutFile $ZipPath -UseBasicParsing

    $ExtractPath = Join-Path $WorkRoot "extracted"
    Expand-Archive -LiteralPath $ZipPath -DestinationPath $ExtractPath -Force
    $RepoRoot = Get-ChildItem -LiteralPath $ExtractPath -Directory | Select-Object -First 1
    if (!$RepoRoot) { throw "GitHub archive is empty or has an unexpected structure." }

    foreach ($FolderName in @("QoL Tools.tab", "lib")) {
        if (!(Test-Path (Join-Path $RepoRoot.FullName $FolderName))) {
            throw "Archive is missing '$FolderName'. No installation changes were made."
        }
    }

    New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
    foreach ($FolderName in @("QoL Tools.tab", "lib")) {
        $Current = Join-Path $ExtensionRoot $FolderName
        if (Test-Path $Current) {
            Copy-Item -LiteralPath $Current -Destination (Join-Path $BackupRoot $FolderName) -Recurse -Force
        }
    }

    Write-Host "Installing updated folders..."
    foreach ($FolderName in @("QoL Tools.tab", "lib")) {
        $Destination = Join-Path $ExtensionRoot $FolderName
        if (Test-Path $Destination) { Remove-Item -LiteralPath $Destination -Recurse -Force }
        Copy-Item -LiteralPath (Join-Path $RepoRoot.FullName $FolderName) -Destination $Destination -Recurse -Force
    }

    Write-Host "`nUPDATE COMPLETED SUCCESSFULLY" -ForegroundColor Green
    Write-Host "Backup: $BackupRoot"
    Write-Host "Reload pyRevit (or restart Revit) to load the updated tools."
}
catch {
    Write-Host "`nUPDATE FAILED: $($_.Exception.Message)" -ForegroundColor Red
    if (Test-Path $BackupRoot) { Write-Host "Previous files backed up at: $BackupRoot" -ForegroundColor Yellow }
    Write-Host "Check token permissions, repository access, and internet connection."
}
finally {
    if (Test-Path $WorkRoot) { Remove-Item -LiteralPath $WorkRoot -Recurse -Force -ErrorAction SilentlyContinue }
    Read-Host "`nPress Enter to close"
}

#requires -Version 5.1
<#
QoL Tools - Push the complete local extension folder to GitHub.

Place this script (and its BAT launcher) in the repository/extension root,
next to "QoL Tools.Tab" and "lib". The destination is:
  https://github.com/Pesochek33/PyRevit-Scripts.git
  branch: main

No GitHub token is stored in this script. Git authentication is delegated to
Git Credential Manager / the user's normal Git credential configuration.
#>

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Owner = 'Pesochek33'
$Repository = 'PyRevit-Scripts'
$RemoteUrl = "https://github.com/$Owner/$Repository.git"
$TargetBranch = 'main'
$RequiredFolders = @('QoL Tools.Tab', 'lib')
$SourceRoot = [System.IO.Path]::GetFullPath($PSScriptRoot)
$TempRoot = Join-Path $env:TEMP ('QoLToolsGitPush_' + [Guid]::NewGuid().ToString('N'))
$UsingTemporaryClone = $false
$WorkingRoot = $SourceRoot
$ExitCode = 0

function Write-Heading([string]$Text) {
    Write-Host ''
    Write-Host $Text -ForegroundColor Cyan
    Write-Host ('-' * $Text.Length) -ForegroundColor DarkCyan
}

function Invoke-Git {
    param(
        [Parameter(Mandatory = $true)][string]$Directory,
        [Parameter(Mandatory = $true)][string[]]$GitArguments,
        [switch]$AllowNonZero
    )

    Push-Location -LiteralPath $Directory
    # Git writes informational line-ending notices to stderr. In PowerShell 7,
    # native stderr can become ErrorRecords; with ErrorActionPreference=Stop
    # that can abort this function even when Git exits successfully. Treat
    # native stderr as captured command output and rely on Git's exit code to
    # distinguish warnings from real failures.
    $previousErrorActionPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $output = @(& git @GitArguments 2>&1)
        $code = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousErrorActionPreference
        Pop-Location
    }

    if (!$AllowNonZero -and $code -ne 0) {
        $message = ($output | ForEach-Object { [string]$_ }) -join [Environment]::NewLine
        throw "Git command failed (exit code $code): git $($GitArguments -join ' ')`n$message"
    }
    return [PSCustomObject]@{ ExitCode = $code; Output = @($output) }
}

function Test-SecretPatterns {
    param([string]$Root)

    # Build signature fragments so the scanner does not flag its own source.
    $patPrefix = 'github' + '_pat_'
    $classicPrefixes = @(('gh' + 'p_'), ('gh' + 'o_'), ('gh' + 'u_'), ('gh' + 's_'), ('gh' + 'r_'))
    $patterns = @((([regex]::Escape($patPrefix)) + '[A-Za-z0-9_]{20,}'))
    foreach ($prefix in $classicPrefixes) {
        $patterns += (([regex]::Escape($prefix)) + '[A-Za-z0-9]{20,}')
    }
    $patterns += 'AKIA[0-9A-Z]{16}'
    $privateKeyStart = '-----' + 'BEGIN '
    $privateKeyEnd = 'PRIVATE' + ' KEY-----'
    $patterns += ([regex]::Escape($privateKeyStart) + '([A-Z ]+ )?' + [regex]::Escape($privateKeyEnd))

    $textExtensions = @('.py','.ps1','.bat','.cmd','.ini','.json','.yaml','.yml','.txt','.xml','.config','.env','.md','.toml','.cfg','.properties')
    $found = New-Object System.Collections.Generic.List[string]

    Get-ChildItem -LiteralPath $Root -File -Recurse -Force -ErrorAction SilentlyContinue |
        Where-Object {
            $relative = $_.FullName.Substring($Root.Length).TrimStart([char[]]@('\','/'))
            ($relative -notmatch '(^|[\\/])\.git([\\/]|$)') -and
            ($relative -notmatch '(^|[\\/])__pycache__([\\/]|$)') -and
            ($textExtensions -contains $_.Extension.ToLowerInvariant()) -and
            $_.Length -le 5MB
        } |
        ForEach-Object {
            $file = $_
            try {
                $content = [System.IO.File]::ReadAllText($file.FullName)
                foreach ($pattern in $patterns) {
                    if ([regex]::IsMatch($content, $pattern)) {
                        $relative = $file.FullName.Substring($Root.Length).TrimStart([char[]]@('\','/'))
                        $found.Add($relative)
                        break
                    }
                }
            }
            catch {
                Write-Host "Warning: could not scan $($file.Name): $($_.Exception.Message)" -ForegroundColor Yellow
            }
        }

    return @($found | Select-Object -Unique)
}

function Confirm-RequiredFolderStructure([string]$Root) {
    foreach ($folder in $RequiredFolders) {
        if (!(Test-Path -LiteralPath (Join-Path $Root $folder) -PathType Container)) {
            throw "Required folder '$folder' was not found in '$Root'. Put this script in the folder containing 'QoL Tools.Tab' and 'lib'."
        }
    }
}

function Normalize-GitRemote([string]$Url) {
    if ([string]::IsNullOrWhiteSpace($Url)) { return '' }
    $value = $Url.Trim()
    $value = $value -replace '^git@github\.com:', 'https://github.com/'
    $value = $value -replace '\.git$', ''
    return $value.TrimEnd('/').ToLowerInvariant()
}

try {
    Write-Host '============================================================' -ForegroundColor Cyan
    Write-Host '             QoL Tools - Push to GitHub' -ForegroundColor Cyan
    Write-Host '============================================================' -ForegroundColor Cyan
    Write-Host "Source folder : $SourceRoot"
    Write-Host "GitHub repo   : $RemoteUrl"
    Write-Host "Target branch : $TargetBranch"

    if (!(Get-Command git -ErrorAction SilentlyContinue)) {
        throw 'Git was not found. Install Git for Windows (including Git Credential Manager), then run this script again.'
    }
    $gitVersion = Invoke-Git -Directory $SourceRoot -GitArguments @('--version')
    Write-Host "Git version   : $($gitVersion.Output -join ' ')" -ForegroundColor Gray

    Confirm-RequiredFolderStructure -Root $SourceRoot

    Write-Heading '1. Checking local folder and repository'
    if (Test-Path -LiteralPath (Join-Path $SourceRoot '.git')) {
        # Work directly in the existing clone so tracked deletions are included.
        $WorkingRoot = $SourceRoot
        $originResult = Invoke-Git -Directory $WorkingRoot -GitArguments @('remote','get-url','origin') -AllowNonZero
        if ($originResult.ExitCode -eq 0) {
            $origin = [string]($originResult.Output | Select-Object -First 1)
            if ((Normalize-GitRemote $origin) -ne (Normalize-GitRemote $RemoteUrl)) {
                throw "This folder's origin is '$origin', not '$RemoteUrl'. No changes were pushed."
            }
        }
        else {
            Invoke-Git -Directory $WorkingRoot -GitArguments @('remote','add','origin',$RemoteUrl) | Out-Null
        }

        $branchResult = Invoke-Git -Directory $WorkingRoot -GitArguments @('branch','--show-current')
        $localBranch = [string]($branchResult.Output | Select-Object -First 1)
        if ($localBranch -ne $TargetBranch) {
            throw "Current local branch is '$localBranch', not '$TargetBranch'. Switch to main before running this script. No files were pushed."
        }
    }
    else {
        # Plain folder (not a clone): clone remote to TEMP, then overlay the
        # user's folder. This preserves existing remote-only files and history.
        $UsingTemporaryClone = $true
        New-Item -ItemType Directory -Path $TempRoot -Force | Out-Null
        $WorkingRoot = Join-Path $TempRoot 'repository'
        Write-Host 'This folder is not a Git clone. Creating a temporary clone of the public repository...'
        Invoke-Git -Directory $TempRoot -GitArguments @('clone','--branch',$TargetBranch,'--single-branch',$RemoteUrl,$WorkingRoot) | Out-Null

        Write-Host 'Copying local files over the repository copy (remote-only files are preserved)...'
        $robocopyArgs = @(
            $SourceRoot, $WorkingRoot,
            '/E', '/COPY:DAT', '/DCOPY:DAT', '/R:2', '/W:1',
            '/XD', (Join-Path $SourceRoot '.git'), (Join-Path $SourceRoot '__pycache__'),
            '/XF', '*.pyc', '*.pyo',
            '/NFL', '/NDL', '/NJH', '/NJS', '/NP'
        )
        & robocopy.exe @robocopyArgs | Out-Null
        $robocopyCode = $LASTEXITCODE
        if ($robocopyCode -ge 8) {
            throw "Robocopy failed with exit code $robocopyCode. No GitHub push was attempted."
        }
    }

    Write-Heading '2. Scanning for common credential patterns'
    $secretFiles = Test-SecretPatterns -Root $SourceRoot
    if ($secretFiles.Count -gt 0) {
        Write-Host 'Potential credentials were found in these files:' -ForegroundColor Red
        $secretFiles | ForEach-Object { Write-Host "  - $_" -ForegroundColor Red }
        throw 'Remove these credentials before pushing to the public repository. This script stopped before staging files.'
    }
    Write-Host 'No common GitHub/AWS private-key patterns detected.' -ForegroundColor Green

    Write-Heading '3. Checking Git identity'
    $nameResult = Invoke-Git -Directory $WorkingRoot -GitArguments @('config','user.name') -AllowNonZero
    $emailResult = Invoke-Git -Directory $WorkingRoot -GitArguments @('config','user.email') -AllowNonZero
    $gitName = if ($nameResult.ExitCode -eq 0) { [string]($nameResult.Output | Select-Object -First 1) } else { '' }
    $gitEmail = if ($emailResult.ExitCode -eq 0) { [string]($emailResult.Output | Select-Object -First 1) } else { '' }

    if ([string]::IsNullOrWhiteSpace($gitName)) {
        $gitName = Read-Host 'Git commit author name'
        if ([string]::IsNullOrWhiteSpace($gitName)) { throw 'A Git author name is required.' }
        Invoke-Git -Directory $WorkingRoot -GitArguments @('config','user.name',$gitName) | Out-Null
    }
    if ([string]::IsNullOrWhiteSpace($gitEmail)) {
        $gitEmail = Read-Host 'Git commit email address'
        if ([string]::IsNullOrWhiteSpace($gitEmail)) { throw 'A Git author email is required.' }
        Invoke-Git -Directory $WorkingRoot -GitArguments @('config','user.email',$gitEmail) | Out-Null
    }

    Write-Heading '4. Staging changes'
    Invoke-Git -Directory $WorkingRoot -GitArguments @('add','-A') | Out-Null
    $diffCheck = Invoke-Git -Directory $WorkingRoot -GitArguments @('diff','--cached','--quiet') -AllowNonZero
    if ($diffCheck.ExitCode -eq 0) {
        Write-Host 'There are no new changes to push. GitHub is already up to date with this folder.' -ForegroundColor Green
        exit 0
    }
    elseif ($diffCheck.ExitCode -ne 1) {
        throw 'Could not inspect staged changes.'
    }

    $stat = Invoke-Git -Directory $WorkingRoot -GitArguments @('diff','--cached','--stat')
    Write-Host ''
    Write-Host 'Files that will be included:' -ForegroundColor Yellow
    $stat.Output | ForEach-Object { Write-Host ([string]$_) }
    Write-Host ''

    $messageDefault = 'Update QoL Tools - ' + (Get-Date -Format 'yyyy-MM-dd HH:mm')
    $message = Read-Host "Commit message (Enter for '$messageDefault')"
    if ([string]::IsNullOrWhiteSpace($message)) { $message = $messageDefault }

    Write-Host ''
    Write-Host 'This will push the staged changes to the PUBLIC GitHub repository.' -ForegroundColor Yellow
    Write-Host 'The push is non-forced: Git will reject it if remote history cannot be safely updated.' -ForegroundColor Yellow
    $confirmation = Read-Host 'Type PUSH to commit and continue'
    if ($confirmation -cne 'PUSH') {
        throw 'Cancelled by user. No commit or push was performed.'
    }

    Write-Heading '5. Creating commit'
    Invoke-Git -Directory $WorkingRoot -GitArguments @('commit','-m',$message) | ForEach-Object {
        $_.Output | ForEach-Object { Write-Host ([string]$_) }
    }

    Write-Heading '6. Synchronizing with GitHub'
    Invoke-Git -Directory $WorkingRoot -GitArguments @('fetch','origin',$TargetBranch) | Out-Null

    # If remote main advanced, rebase this new local commit on top of it.
    # Never force-push. Abort a failed rebase and keep the user's commit safe.
    $ancestor = Invoke-Git -Directory $WorkingRoot -GitArguments @('merge-base','--is-ancestor',"origin/$TargetBranch",'HEAD') -AllowNonZero
    if ($ancestor.ExitCode -eq 1) {
        Write-Host 'Remote main has commits not in this local checkout. Rebasing your commit on top of remote main...'
        $pull = Invoke-Git -Directory $WorkingRoot -GitArguments @('pull','--rebase','origin',$TargetBranch) -AllowNonZero
        if ($pull.ExitCode -ne 0) {
            Invoke-Git -Directory $WorkingRoot -GitArguments @('rebase','--abort') -AllowNonZero | Out-Null
            $pullText = ($pull.Output | ForEach-Object { [string]$_ }) -join [Environment]::NewLine
            throw "Could not rebase safely. Rebase was aborted; no force push was attempted.`n$pullText"
        }
    }
    elseif ($ancestor.ExitCode -ne 0) {
        throw 'Could not compare local and remote Git history. Push cancelled.'
    }

    Write-Heading '7. Pushing to GitHub'
    Write-Host 'Git may open a browser window for GitHub sign-in. Complete that sign-in if requested.' -ForegroundColor Yellow
    Invoke-Git -Directory $WorkingRoot -GitArguments @('push','origin',"HEAD:$TargetBranch") | ForEach-Object {
        $_.Output | ForEach-Object { Write-Host ([string]$_) }
    }

    $commit = Invoke-Git -Directory $WorkingRoot -GitArguments @('rev-parse','--short','HEAD')
    Write-Host ''
    Write-Host 'PUSH COMPLETED SUCCESSFULLY' -ForegroundColor Green
    Write-Host "Commit: $($commit.Output -join '')"
    Write-Host "Repository: https://github.com/$Owner/$Repository"
    Write-Host "Branch: $TargetBranch"
    if ($UsingTemporaryClone) {
        Write-Host 'Note: this was a temporary Git clone; your source folder was not converted into a Git repository.' -ForegroundColor Gray
    }
}
catch {
    $ExitCode = 1
    Write-Host ''
    Write-Host ('PUSH FAILED: ' + $_.Exception.Message) -ForegroundColor Red
    Write-Host ''
    Write-Host 'No force-push was used. If GitHub authentication failed, install/update Git for Windows with Git Credential Manager and sign in to your GitHub account.' -ForegroundColor Yellow
}
finally {
    if ($UsingTemporaryClone -and (Test-Path -LiteralPath $TempRoot)) {
        Remove-Item -LiteralPath $TempRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}

exit $ExitCode

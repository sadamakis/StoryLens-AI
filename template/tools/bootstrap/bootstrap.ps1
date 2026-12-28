<#
.SYNOPSIS
    StoryLens bootstrap: set up this machine, and optionally create a new team repo.

.DESCRIPTION
    New team repo : run bootstrap.ps1 from the StoryLens template folder (or pass -Template <path or Git URL>).
    Joining a team: clone the team repo and run tools\bootstrap\bootstrap.ps1 from it.

    The script asks where the team repo and the Python virtual environment should live, warns about
    cloud-synced folders (OneDrive, Dropbox, iCloud, Google Drive, Box), installs the StoryLens CLI and
    checks the machine. It never asks for database passwords.

.EXAMPLE
    .\bootstrap.ps1
.EXAMPLE
    .\bootstrap.ps1 -RepoPath D:\repos\sales-storylens -VenvPath D:\venvs\sales-storylens
.EXAMPLE
    .\bootstrap.ps1 -DeckTemplate D:\brand\company.potx -WorkbookTemplate D:\brand\company.xlsx
#>
[CmdletBinding()]
param(
    [string]$Template,
    [string]$RepoPath,
    [string]$VenvPath,
    [string]$DeckTemplate,
    [string]$WorkbookTemplate,
    [switch]$NonInteractive,
    [switch]$InitialCommit,
    [switch]$NoGit,
    [string[]]$CopierArgs = @()
)

$ErrorActionPreference = 'Stop'

function Write-Step([string]$Message) { Write-Host "`n==> $Message" -ForegroundColor Cyan }
function Write-Warn([string]$Message) { Write-Host "WARN  $Message" -ForegroundColor Yellow }

function Read-Answer([string]$Prompt, [string]$Default) {
    if ($NonInteractive) { return $Default }
    $suffix = if ($Default) { " [$Default]" } else { '' }
    $answer = Read-Host "$Prompt$suffix"
    if ([string]::IsNullOrWhiteSpace($answer)) { return $Default }
    return $answer.Trim().Trim('"')
}

function Read-YesNo([string]$Prompt, [bool]$Default) {
    if ($NonInteractive) { return $Default }
    $hint = if ($Default) { '[Y/n]' } else { '[y/N]' }
    $answer = Read-Host "$Prompt $hint"
    if ([string]::IsNullOrWhiteSpace($answer)) { return $Default }
    return $answer.Trim().ToLower().StartsWith('y')
}

function Invoke-Native([string]$Exe, [string[]]$Arguments, [string]$What) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$What failed (exit code $LASTEXITCODE)." }
}

function Get-CloudProvider([string]$Path) {
    $full = [IO.Path]::GetFullPath($Path).ToLower()
    foreach ($var in 'OneDrive', 'OneDriveCommercial', 'OneDriveConsumer') {
        $root = [Environment]::GetEnvironmentVariable($var)
        if ($root -and $full.StartsWith([IO.Path]::GetFullPath($root).ToLower())) { return 'OneDrive' }
    }
    foreach ($part in $full.Split([IO.Path]::DirectorySeparatorChar)) {
        if ($part.StartsWith('onedrive')) { return 'OneDrive' }
        if ($part -eq 'dropbox' -or $part.StartsWith('dropbox (')) { return 'Dropbox' }
        if ($part -in @('icloud drive', 'iclouddrive', 'mobile documents')) { return 'iCloud Drive' }
        if ($part -in @('google drive', 'googledrive', 'my drive')) { return 'Google Drive' }
        if ($part -in @('box', 'box sync')) { return 'Box' }
    }
    return $null
}

function Test-LocationChoice([string]$Path, [string]$What) {
    $provider = Get-CloudProvider $Path
    if (-not $provider) { return $true }
    Write-Warn "$What is inside $provider ($Path)."
    Write-Warn 'Cloud sync can lock or corrupt Git folders and virtual environments; a local folder is recommended.'
    if ($NonInteractive) { return $true }
    return (Read-YesNo 'Use this location anyway?' $false)
}

function Find-Python {
    $ErrorActionPreference = 'Continue'
    # No quotes inside: Windows PowerShell 5.1 strips embedded double quotes from native arguments.
    $check = 'import sys; print(*sys.version_info[:2], sep=chr(46)); sys.exit(0 if sys.version_info >= (3, 10) else 1)'
    foreach ($candidate in @(@('py', '-3'), @('python3'), @('python'))) {
        $exe = $candidate[0]
        $prefix = @($candidate | Select-Object -Skip 1)
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        try { $version = & $exe @prefix -c $check 2>$null } catch { continue }
        if ($LASTEXITCODE -eq 0 -and $version) {
            return @{ Exe = $exe; Prefix = $prefix; Version = "$version".Trim() }
        }
    }
    return $null
}

function Get-VenvPython([string]$Venv) {
    foreach ($rel in 'Scripts\python.exe', 'bin/python') {
        $candidate = Join-Path $Venv $rel
        if (Test-Path $candidate) { return $candidate }
    }
    return $null
}

function Select-DeliverableTemplate([string]$Kind, [string]$Label, [string]$Types, [string]$Given) {
    # Only offered when the team makes this kind of deliverable (scaffold created brand\<kind>.*).
    if (-not (Get-ChildItem -Path 'brand' -Filter "$Kind.*" -ErrorAction SilentlyContinue)) { return }
    $path = $Given
    if (-not $path) { $path = Read-Answer "Path to your own $Label template ($Types), or press Enter to keep the neutral one" '' }
    while ($path) {
        & $venvPython -m storylens brand use "--$Kind" $path
        if ($LASTEXITCODE -eq 0) { return }
        if ($NonInteractive) { throw "Could not use the $Label template $path." }
        $path = Read-Answer 'Try another path, or press Enter to keep the neutral one' ''
    }
    Write-Host "Keeping the neutral $Label template. You can change it later: storylens brand use --$Kind <file>"
}

Write-Host 'StoryLens - from trusted data to executive stories.' -ForegroundColor Cyan

# -- Mode: new team repo or join an existing one --------------------------------------------------
$existingRepo = $null
if (-not $Template) {
    $candidate = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
    if (Test-Path (Join-Path $candidate 'storylens.yaml')) { $existingRepo = $candidate }
}
if (-not $Template -and -not $existingRepo) {
    throw 'Run bootstrap.ps1 from the StoryLens template folder (or pass -Template), or from inside a team repo.'
}

# -- Python ---------------------------------------------------------------------------------------
Write-Step 'Checking Python'
$python = Find-Python
if (-not $python) {
    throw 'Python 3.10 or newer was not found. Install it from https://www.python.org/downloads/ (or: winget install Python.Python.3.12), then run this script again.'
}
Write-Host "Found Python $($python.Version) ($($python.Exe))"

# -- Where things live on THIS machine ------------------------------------------------------------
Write-Step 'Choosing locations on this machine'
if ($existingRepo) {
    $RepoPath = $existingRepo
    Write-Host "Team repo: $RepoPath"
} else {
    while ($true) {
        $default = if ($RepoPath) { $RepoPath } else { Join-Path (Get-Location) 'team-storylens' }
        $RepoPath = [IO.Path]::GetFullPath((Read-Answer 'Where should the new team repo be created? (folder path)' $default))
        $occupied = (Test-Path $RepoPath) -and @(Get-ChildItem -Force $RepoPath).Count -gt 0
        if ($occupied) {
            Write-Warn "$RepoPath already exists and is not empty. Choose a new or empty folder."
            if ($NonInteractive) { throw 'Repo folder is not empty.' }
            $RepoPath = $null
            continue
        }
        if (Test-LocationChoice $RepoPath 'The team repo') { break }
        $RepoPath = $null
    }
}

while ($true) {
    $leaf = Split-Path $RepoPath -Leaf
    $default = if ($VenvPath) { $VenvPath } else { Join-Path (Join-Path $HOME '.venvs') $leaf }
    $VenvPath = [IO.Path]::GetFullPath((Read-Answer 'Where should the Python virtual environment live? (folder path)' $default))
    if (Test-LocationChoice $VenvPath 'The virtual environment') { break }
    $VenvPath = $null
}

# -- Virtual environment and tools ----------------------------------------------------------------
Write-Step "Preparing the virtual environment in $VenvPath"
$venvPython = Get-VenvPython $VenvPath
if (-not $venvPython) {
    Invoke-Native $python.Exe ($python.Prefix + @('-m', 'venv', $VenvPath)) 'Creating the virtual environment'
    $venvPython = Get-VenvPython $VenvPath
}
Invoke-Native $venvPython @('-m', 'pip', 'install', '--quiet', '--upgrade', 'pip') 'Upgrading pip'
Invoke-Native $venvPython @('-m', 'pip', 'install', '--quiet', 'copier>=9.4') 'Installing Copier'

if (-not $existingRepo) {
    Write-Step 'Creating the team repo (answer the team questions)'
    Invoke-Native $venvPython (@('-m', 'copier', 'copy') + $CopierArgs + @($Template, $RepoPath)) 'Creating the team repo'
}

Write-Step 'Installing the StoryLens command-line tool'
$toolPath = Join-Path $RepoPath 'tools/storylens'
# Decks and workbooks need python-pptx and openpyxl, unless the team switched both off at setup.
$office = & $venvPython -c "import sys, yaml; a = yaml.safe_load(open(sys.argv[1])) or {}; print(int(bool(a.get('output_powerpoint', True) or a.get('output_excel', True))))" (Join-Path $RepoPath '.copier-answers.yml') 2>$null
$base = if ("$office".Trim() -ne '0') { "$toolPath[office]" } else { $toolPath }
Invoke-Native $venvPython @('-m', 'pip', 'install', '--quiet', '-e', $base) 'Installing the StoryLens CLI'
# Database drivers for the team's platforms; a driver that fails to install is reported, not fatal.
$drivers = & $venvPython -c "import sys, yaml; a = yaml.safe_load(open(sys.argv[1])) or {}; p = a.get('db_platforms') or ''; p = p if isinstance(p, list) else str(p).split(','); known = ('sqlserver', 'snowflake', 'databricks', 'postgres', 'redshift', 'bigquery', 'oracle'); print(','.join(s.strip().lower() for s in p if s.strip().lower() in known))" (Join-Path $RepoPath '.copier-answers.yml') 2>$null
if ("$drivers".Trim()) {
    & $venvPython -m pip install --quiet -e "$toolPath[$("$drivers".Trim())]"
    if ($LASTEXITCODE -ne 0) { Write-Warn "Some database drivers didn't install ($drivers). storylens doctor shows what's missing." }
}

Push-Location $RepoPath
try {
    Invoke-Native $venvPython @('-m', 'storylens', 'register-machine', '--venv', $VenvPath) 'Registering this machine'
    Invoke-Native $venvPython @('-m', 'storylens', 'scaffold') 'Creating domain folders'

    if (-not $existingRepo -and (Test-Path 'brand')) {
        Write-Step 'Deliverable templates (PowerPoint and Excel)'
        Write-Host 'Agents build decks and workbooks from the templates in the brand folder. It starts with neutral'
        Write-Host 'StoryLens templates (no company name or logo). You can use your company''s own templates instead.'
        Select-DeliverableTemplate 'deck' 'PowerPoint' '.potx or .pptx' $DeckTemplate
        Select-DeliverableTemplate 'workbook' 'Excel' '.xlsx or .xltx' $WorkbookTemplate
    }
    Invoke-Native $venvPython @('-m', 'storylens', 'build') 'Generating agent files'

    if (-not $existingRepo -and (Get-Command git -ErrorAction SilentlyContinue) -and -not (Test-Path '.git')) {
        Write-Step 'Version control (Git)'
        Write-Host 'Git keeps the history of this team folder. It is needed to share the folder with teammates'
        Write-Host '(through GitHub, Azure DevOps or GitLab) and to receive StoryLens updates. Everything stays on'
        Write-Host 'this computer until you choose to upload it.'
        $useGit = -not $NoGit
        if ($useGit -and -not $InitialCommit) { $useGit = Read-YesNo 'Track this team folder with Git and save a first version now?' $true }
        if ($useGit) {
            $branch = & $venvPython -c "import yaml; print(yaml.safe_load(open('.copier-answers.yml')).get('default_branch') or 'main')"
            if ($LASTEXITCODE -ne 0 -or -not $branch) { $branch = 'main' }
            Invoke-Native 'git' @('init', '--quiet', "--initial-branch=$("$branch".Trim())") 'git init'
            Invoke-Native 'git' @('add', '-A') 'git add'
            & git commit --quiet -m 'chore: create team repo from StoryLens template'
            if ($LASTEXITCODE -eq 0) {
                Write-Host "Git is set up and the first version is saved (branch: $("$branch".Trim()))."
            } else {
                Write-Warn 'Git is set up, but the first version could not be saved (is your Git name/email set?).'
                Write-Warn 'Run later in the team folder: git add -A, then git commit -m "first version"'
            }
        } else {
            Write-Host 'Skipped. To set it up later, run in the team folder: git init, git add -A, git commit -m "first version"'
        }
    }

    Write-Step 'Checking this machine'
    & $venvPython -m storylens doctor
} finally {
    Pop-Location
}

$activate = Join-Path $VenvPath 'Scripts\Activate.ps1'
Write-Host "`nDone. Next steps:" -ForegroundColor Green
Write-Host "  1. Activate the environment:   & '$activate'"
Write-Host "  2. Open the repo:              code '$RepoPath'"
Write-Host '  3. Describe your team in knowledge/team.md and add connections to storylens.yaml.'

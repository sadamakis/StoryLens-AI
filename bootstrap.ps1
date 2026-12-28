<#
.SYNOPSIS
    Create a new StoryLens team repo from this template and set up this machine.
    Same options as template\tools\bootstrap\bootstrap.ps1 (run Get-Help on that file for details).
#>
[CmdletBinding()]
param(
    [string]$RepoPath,
    [string]$VenvPath,
    [string]$DeckTemplate,
    [string]$WorkbookTemplate,
    [switch]$NonInteractive,
    [switch]$InitialCommit,
    [switch]$NoGit,
    [string[]]$CopierArgs = @()
)
& (Join-Path $PSScriptRoot 'template\tools\bootstrap\bootstrap.ps1') -Template $PSScriptRoot @PSBoundParameters

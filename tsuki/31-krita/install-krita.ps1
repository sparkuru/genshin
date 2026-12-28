<#
.SYNOPSIS
Install a verified portable Krita ZIP. -Dir appends krita, -Path is exact.
.EXAMPLE
.\install-krita.ps1 -ArchivePath C:\Downloads\krita.zip -Dir D:\software -Yes
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true)][string]$ArchivePath,
    [Alias('Path')][string]$Destination = 'D:\software\krita',
    [ValidatePattern('^[a-fA-F0-9]{64}$')]
    [string]$ExpectedSha256 = '87278594fac0267680303280e410578388d606aec5a290f2b0d009909f4254f0',
    [string]$Dir,
    [switch]$Yes
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# Keep the UI local so the installer remains a standalone Windows PowerShell 5.1 script.
$installConsole = $Host.Name -eq 'ConsoleHost' -and -not [Console]::IsInputRedirected -and
    -not [Console]::IsOutputRedirected -and -not ([Environment]::GetCommandLineArgs() -match '^-NonI(nteractive)?$')
$installColor = $installConsole -and $env:TERM -ne 'dumb' -and -not (Test-Path Env:NO_COLOR)
$nativeConfirm = $PSBoundParameters.ContainsKey('Confirm')

function Write-InstallLine {
    param([string]$Label, [string]$Value, [string]$Tone = 'Cyan')
    $style = @{}
    if ($installColor) { $style.ForegroundColor = $Tone }
    if (-not $Value) { Write-Host $Label @style; return }
    if ($installConsole -and [Console]::WindowWidth -lt 56) {
        Write-Host "  $Label" @style
        Write-Host "    $Value"
    } else {
        Write-Host ('  {0,-17}  ' -f $Label) @style -NoNewline
        Write-Host $Value
    }
}

function Resolve-InstallDirectory {
    param([string]$Parent, [string]$Name, [string]$Marker)
    if ([string]::IsNullOrWhiteSpace($Parent) -or $Parent -match '[\x00-\x1f]') { throw 'Invalid -Dir.' }
    $base = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Parent)
    $nested = Join-Path $base $Name
    $direct = $base.TrimEnd('\', '/')
    if ($Yes -or $WhatIfPreference -or [IO.Path]::GetFileName($direct) -ine $Name) { return $nested }
    if ($Marker) {
        if (Test-Path -LiteralPath (Join-Path $nested $Marker) -PathType Leaf) { return $nested }
        if (Test-Path -LiteralPath (Join-Path $direct $Marker) -PathType Leaf) { return $direct }
    }
    Write-Host 'Install location'
    Write-InstallLine '1. Direct' "$direct (default)"
    Write-InstallLine '2. Nested' $nested
    if ($installColor -and [Console]::WindowWidth -ge 32) {
        Write-InstallLine 'Up/Down move   Enter accept   Esc cancel' '' DarkGray
        $choice = 1
        while ($true) {
            Write-Host "`r  > $choice " -ForegroundColor Cyan -NoNewline
            $key = [Console]::ReadKey($true).Key
            if ($key -eq 'Enter') { Write-Host; break }
            if ($key -eq 'Escape') { Write-Host; throw 'Cancelled' }
            if ($key -in 'UpArrow', 'DownArrow') { $choice = 3 - $choice }
            elseif ($key -in 'D1', 'NumPad1') { $choice = 1 }
            elseif ($key -in 'D2', 'NumPad2') { $choice = 2 }
            else { Write-Host; throw 'Choose 1 or 2.' }
        }
    } else {
        $choice = Read-Host 'Choice [1/2, default 1]'
        if ($null -eq $choice) { throw 'Confirmation required. Use -Yes for unattended installation.' }
        if ($choice -eq '') { $choice = '1' }
    }
    if ($choice -eq '1') { return $direct }
    if ($choice -eq '2') { return $nested }
    throw 'Choose 1 or 2.'
}

function Show-InstallChanges {
    param([string]$Name, [string]$Verb, [string]$Location, [string]$Note)
    Write-InstallLine $Name
    Write-Host 'Changes'
    $tone = if ($Verb -eq 'create') { 'Cyan' } else { 'Yellow' }
    Write-InstallLine "$Verb program" $Location $tone
    Write-InstallLine 'Details' $Note DarkGray
    # Preserve unattended legacy calls and explicit PowerShell confirmation preferences.
    if ($Yes -or $WhatIfPreference -or $nativeConfirm -or (-not $installConsole -and -not $Dir)) { return }
    if ((Read-Host 'Confirm changes? [y/N]') -notin 'y', 'yes') { throw 'Cancelled' }
}


if ($env:OS -ne 'Windows_NT') {
    throw 'This script requires Windows.'
}
if (-not (Test-Path -LiteralPath $ArchivePath -PathType Leaf)) {
    throw "Krita ZIP not found: $ArchivePath"
}
$archive = Get-Item -LiteralPath $ArchivePath -Force
if (($archive.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw 'Refusing to use an archive that is a reparse point.'
}
if ($archive.Extension -ine '.zip') {
    throw 'ArchivePath must point to a ZIP file.'
}
$actualSha256 = (Get-FileHash -LiteralPath $archive.FullName -Algorithm SHA256).Hash
if ($actualSha256 -ine $ExpectedSha256) {
    throw "Archive SHA-256 mismatch. Actual: $actualSha256"
}

if ($PSBoundParameters.ContainsKey('Dir')) {
    if ($PSBoundParameters.ContainsKey('Destination')) { throw 'Use either -Dir or -Path.' }
    $Destination = Resolve-InstallDirectory $Dir 'krita' ''
}
$destinationPath = [System.IO.Path]::GetFullPath($Destination).TrimEnd('\')
if (Test-Path -LiteralPath $destinationPath) {
    throw "Destination already exists; choose an empty path instead: $destinationPath"
}
$parent = Split-Path -Path $destinationPath -Parent
if (-not (Test-Path -LiteralPath $parent -PathType Container)) {
    throw "Destination parent does not exist: $parent"
}
$parentItem = Get-Item -LiteralPath $parent -Force
if (($parentItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw 'Refusing to install into a reparse-point parent directory.'
}

Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::OpenRead($archive.FullName)
try {
    foreach ($entry in $zip.Entries) {
        $entryName = $entry.FullName.Replace('\', '/')
        if ($entryName.StartsWith('/') -or $entryName -match '(^|/)\.\.(/|$)' -or $entryName -match '^[A-Za-z]:') {
            throw "Unsafe path in ZIP: $entryName"
        }
    }
} finally {
    $zip.Dispose()
}

Show-InstallChanges 'Krita' 'create' $destinationPath "Verified ZIP $($archive.FullName). Keep settings and user data."
if (-not $PSCmdlet.ShouldProcess($destinationPath, 'Extract verified Krita ZIP')) { return }
$stage = Join-Path $parent ('.krita-extract-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage | Out-Null
try {
    Expand-Archive -LiteralPath $archive.FullName -DestinationPath $stage
    $candidates = @()
    if (Test-Path -LiteralPath (Join-Path $stage 'bin\krita.exe') -PathType Leaf) {
        $candidates += $stage
    }
    foreach ($child in @(Get-ChildItem -LiteralPath $stage -Directory)) {
        if (Test-Path -LiteralPath (Join-Path $child.FullName 'bin\krita.exe') -PathType Leaf) {
            $candidates += $child.FullName
        }
    }
    if ($candidates.Count -ne 1) {
        throw "Expected one Krita portable root containing bin\krita.exe; found $($candidates.Count)."
    }
    [System.IO.Directory]::Move($candidates[0], $destinationPath)
    Write-InstallLine 'Installed' $destinationPath Green
    Write-InstallLine 'Executable' (Join-Path $destinationPath 'bin\krita.exe')
} finally {
    if (Test-Path -LiteralPath $stage -PathType Container) {
        Remove-Item -LiteralPath $stage -Recurse -Force
    }
}

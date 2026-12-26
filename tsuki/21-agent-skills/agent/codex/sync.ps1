# Requires Python 3.11+. Set CODEX_HOME to override the destination.
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$codexDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$files = @{
    'agents.md' = 'AGENTS.md'
    'codex.rules' = 'rules/default.rules'
    'opencode.models.json' = 'opencode.models.json'
}
foreach ($agent in Get-ChildItem -LiteralPath "$PSScriptRoot/agents" -File -Recurse) {
    $relative = $agent.FullName.Substring($PSScriptRoot.Length + 1)
    $files[$relative] = $relative
}

New-Item -ItemType Directory -Path $codexDir -Force | Out-Null
& python "$PSScriptRoot/sync_config.py" "$PSScriptRoot/sync.config.json" $codexDir
if ($LASTEXITCODE -ne 0) { throw 'Codex profile update failed.' }

foreach ($entry in $files.GetEnumerator()) {
    $source = Join-Path $PSScriptRoot $entry.Key
    $target = Join-Path $codexDir $entry.Value
    if ((Test-Path -LiteralPath $target -PathType Leaf) -and
        (Get-FileHash -LiteralPath $source).Hash -eq (Get-FileHash -LiteralPath $target).Hash) {
        continue
    }
    New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
    Copy-Item -LiteralPath $source -Destination $target -Force
}
Write-Output "Synced Codex configuration to $codexDir"

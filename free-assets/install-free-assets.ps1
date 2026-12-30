$ErrorActionPreference = 'Stop'
$packRoot = $PSScriptRoot
$effectCraftPresetDir = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'EffectCraft/Presets'
$effectCraftPack = Join-Path $effectCraftPresetDir 'CreatorForge-Transitions.json'
New-Item -ItemType Directory -Force -Path $effectCraftPresetDir | Out-Null
Copy-Item -LiteralPath (Join-Path $packRoot 'effectcraft/transitions.json') -Destination $effectCraftPack -Force
Write-Output "Installed EffectCraft presets: $effectCraftPack"

$filmCraftDataDir = Join-Path $env:APPDATA 'FilmCraft'
New-Item -ItemType Directory -Force -Path $filmCraftDataDir | Out-Null
$filmCraftPresetPath = Join-Path $filmCraftDataDir 'effect-presets.json'
Copy-Item -LiteralPath (Join-Path $packRoot 'filmcraft/effect-presets.json') -Destination $filmCraftPresetPath -Force
Write-Output "Installed six FilmCraft effect presets: $filmCraftPresetPath"

Write-Output 'Creator Forge free asset installation complete.'

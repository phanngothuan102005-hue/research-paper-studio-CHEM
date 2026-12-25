<#
.SYNOPSIS
    Installs AGENTS.md and the research-paper-studio skill into an Antigravity workspace
    (and optionally into global ~/.gemini/config/skills/ and the 13 curated K-Dense skills).

.PARAMETER TargetWorkspace
    Target research project folder (defaults to current working directory).

.PARAMETER Global
    Also install research-paper-studio globally to ~/.gemini/config/skills/research-paper-studio.

.PARAMETER WithKDense
    Also shallow-clone and install the 13 curated non-overlapping K-Dense companion skills
    into <TargetWorkspace>\.agents\skills\.

.PARAMETER Force
    Overwrite an existing AGENTS.md in TargetWorkspace without skipping.
#>
param(
    [string]$TargetWorkspace = (Get-Location).Path,
    [switch]$Global,
    [switch]$WithHooks,
    [switch]$WithKDense,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'

$repoRoot = $PSScriptRoot
$skillSrc = Join-Path $repoRoot 'skills\research-paper-studio'
$rulesSrc = Join-Path $repoRoot 'AGENTS.md'

if (-not (Test-Path $skillSrc)) { throw "Missing source skill folder: $skillSrc" }
if (-not (Test-Path $rulesSrc)) { throw "Missing source AGENTS.md: $rulesSrc" }

$wsPath = (Resolve-Path -LiteralPath $TargetWorkspace).Path
$wsSkillsDir = Join-Path $wsPath '.agents\skills'
$wsSkillDst = Join-Path $wsSkillsDir 'research-paper-studio'
$wsRulesDst = Join-Path $wsPath 'AGENTS.md'

New-Item -ItemType Directory -Force -Path $wsSkillsDir | Out-Null

# 1. Install research-paper-studio into workspace
if (Test-Path $wsSkillDst) { Remove-Item -Recurse -Force $wsSkillDst }
Copy-Item -Recurse -Force $skillSrc $wsSkillDst
Write-Output "[OK] Installed workspace skill -> $wsSkillDst"

# 2. Install AGENTS.md into workspace
if ((Test-Path $wsRulesDst) -and (-not $Force)) {
    Write-Output "[SKIP] $wsRulesDst already exists (pass -Force to overwrite)."
} else {
    Copy-Item -Force $rulesSrc $wsRulesDst
    Write-Output "[OK] Installed rules -> $wsRulesDst"
}

# 3. Optional Stop QA hook install
if ($WithHooks) {
    $hooksJsonSrc = Join-Path $repoRoot 'hooks.json'
    $hooksDirSrc = Join-Path $repoRoot 'hooks'
    $wsAgentsDir = Join-Path $wsPath '.agents'
    if (Test-Path $hooksJsonSrc) {
        Copy-Item -Force $hooksJsonSrc (Join-Path $wsAgentsDir 'hooks.json')
        Write-Output "[OK] Installed Stop QA hook -> $(Join-Path $wsAgentsDir 'hooks.json')"
    }
    if (Test-Path $hooksDirSrc) {
        $wsHooksDst = Join-Path $wsAgentsDir 'hooks'
        if (Test-Path $wsHooksDst) { Remove-Item -Recurse -Force $wsHooksDst }
        Copy-Item -Recurse -Force $hooksDirSrc $wsHooksDst
        Write-Output "[OK] Installed hook script -> $wsHooksDst"
    }
}

# 4. Optional global install
if ($Global) {
    $globalSkillsDir = Join-Path $env:USERPROFILE '.gemini\config\skills'
    $globalSkillDst = Join-Path $globalSkillsDir 'research-paper-studio'
    New-Item -ItemType Directory -Force -Path $globalSkillsDir | Out-Null
    if (Test-Path $globalSkillDst) { Remove-Item -Recurse -Force $globalSkillDst }
    Copy-Item -Recurse -Force $skillSrc $globalSkillDst
    Write-Output "[OK] Installed global skill -> $globalSkillDst"
}

# 4. Optional 13 curated non-overlapping K-Dense companion skills
if ($WithKDense) {
    $tmp = Join-Path $env:TEMP 'kdense_companion_install'
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null

    try {
        git clone --depth 1 https://github.com/K-Dense-AI/claude-scientific-writer.git "$tmp\claude-scientific-writer"
        if ($LASTEXITCODE -ne 0) { throw "Failed to clone claude-scientific-writer" }

        git clone --depth 1 https://github.com/K-Dense-AI/scientific-agent-skills.git "$tmp\scientific-agent-skills"
        if ($LASTEXITCODE -ne 0) { throw "Failed to clone scientific-agent-skills" }

        $cswSkills = @(
            'scientific-writing',
            'venue-templates',
            'docx',
            'pdf',
            'peer-review',
            'scholar-evaluation',
            'scientific-schematics'
        )
        $sasSkills = @(
            'analytical-method-validation',
            'scientific-visualization',
            'experimental-design',
            'statistical-analysis',
            'statistical-power',
            'uncertainty-and-units'
        )

        foreach ($s in $cswSkills) {
            $src = Join-Path $tmp "claude-scientific-writer\skills\$s"
            $dst = Join-Path $wsSkillsDir $s
            if (-not (Test-Path $src)) { throw "Missing upstream skill: $src" }
            if (Test-Path $dst) { Remove-Item -Recurse -Force $dst }
            Copy-Item -Recurse -Force $src $dst
            Write-Output "[OK] K-Dense companion -> $s"
        }

        foreach ($s in $sasSkills) {
            $src = Join-Path $tmp "scientific-agent-skills\skills\$s"
            $dst = Join-Path $wsSkillsDir $s
            if (-not (Test-Path $src)) { throw "Missing upstream skill: $src" }
            if (Test-Path $dst) { Remove-Item -Recurse -Force $dst }
            Copy-Item -Recurse -Force $src $dst
            Write-Output "[OK] K-Dense companion -> $s"
        }
    } finally {
        if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    }
}

Write-Output "`nDone. Restart or open a fresh Antigravity conversation in '$wsPath' to load all rules and skills."

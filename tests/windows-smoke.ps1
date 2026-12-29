# Run with pwsh -NoProfile -File tests/windows-smoke.ps1 on Windows.
# All chezmoi targets, state and credentials are disposable fixtures.
# On Unix, -SimulateWindows exercises templates and PowerShell, not Windows itself.
param([switch]$SimulateWindows)
$ErrorActionPreference = 'Stop'
if (-not $IsWindows -and -not $SimulateWindows) { throw 'Run on Windows or specify -SimulateWindows for a template check.' }
if (-not $IsWindows) { Write-Host 'Simulating Windows template data on a non-Windows host.' }
$source = Split-Path $PSScriptRoot -Parent
$root = Join-Path ([IO.Path]::GetTempPath()) ("dotfiles-smoke-" + [guid]::NewGuid())
$dest = Join-Path $root 'sample home'
$terminal = 'AppData/Local/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState'
$profileName = 'Documents/PowerShell/Microsoft.PowerShell_profile.ps1'
$settings = Join-Path $dest "$terminal/settings.json"
$config = Join-Path $root 'chezmoi.toml'
$override = @{chezmoi = @{homeDir = $dest; os = 'windows'}} | ConvertTo-Json -Compress
$options = @('--source', $source, '--destination', $dest, '--config', $config,
    '--cache', "$root/cache", '--persistent-state', "$root/state.db",
    '--no-tty', '--no-pager', '--color=false', '--override-data', $override)

function Invoke-TestChezmoi {
    & chezmoi @options @args
    if ($LASTEXITCODE) { throw "chezmoi $args failed with status $LASTEXITCODE" }
}

function Assert-Test($condition, $reason) {
    if (-not $condition) { throw $reason }
}

New-Item -ItemType Directory -Path $dest | Out-Null
try {
    @'
[interpreters.ps1]
command = "pwsh"
args = ["-NoProfile", "-NonInteractive", "-File"]
'@ | Set-Content -LiteralPath $config -Encoding utf8NoBOM
    $managed = (Invoke-TestChezmoi managed) -replace '\\', '/'
    Assert-Test ($managed -notcontains "OneDrive/$profileName") 'OneDrive folder should not be created'
    Assert-Test ($managed -notcontains "$terminal/settings.json") 'Uninstalled Terminal should be ignored'
    Assert-Test (-not ($managed -match '^\.local/|^\.config/(fish|hadron|rex|zed)/|^\.codex/(hooks.json|local-marketplaces/|rules/)|^\.gemini/(config/|settings.json)|^\.copilot/')) 'Unix-only or local state included'
    foreach ($name in @('WindowsPreferences.psm1', 'windows-preferences.ps1', 'windows-preferences.psd1')) {
        Assert-Test ($managed -contains ".config/powershell/$name") "Missing preference file $name"
    }
    $mise = Join-Path $dest '.config/mise/config.toml'
    $defaults = (Invoke-TestChezmoi cat $mise) -join "`n"
    Assert-Test ($defaults -match 'node\s*=\s*[''"]lts[''"]' -and $defaults -match 'npm:@google/clasp[''"]\s*=\s*[''"]latest[''"]') 'Missing mise defaults'
    New-Item -ItemType Directory -Path (Split-Path -Parent $mise) | Out-Null
    @'
[tools]
node = "24"
python = "3.12"
'@ | Set-Content -LiteralPath $mise -Encoding utf8NoBOM
    New-Item -ItemType Directory -Path "$dest/OneDrive/Documents", "$dest/$terminal" | Out-Null
    @'
{
    // Terminal accepts comments, and a machine may already have its own scheme.
    "profiles": { "defaults": { "font": { "weight": "bold" } }, "list": [{ "name": "Local" }] },
    "schemes": [{ "name": "Other" }],
    "actions": [{ "command": "copy", "keys": "ctrl+c" }]
}
'@ | Set-Content -LiteralPath $settings -Encoding utf8NoBOM
    Invoke-TestChezmoi diff --use-builtin-diff | Out-Null
    Invoke-TestChezmoi apply
    Assert-Test ((Test-Path "$dest/$profileName") -and (Test-Path "$dest/OneDrive/$profileName")) 'PowerShell profile missing'
    $data = Get-Content -Raw -LiteralPath $settings | ConvertFrom-Json
    Assert-Test ($data.profiles.defaults.font.face -eq 'JetBrains Mono' -and $data.profiles.defaults.font.weight -eq 'bold') 'Font merge failed'
    Assert-Test ($data.profiles.list[0].name -eq 'Local' -and $data.actions[0].keys -eq 'ctrl+c') 'Machine-specific settings changed'
    Assert-Test ($data.profiles.defaults.colorScheme -eq 'Iceberg' -and $data.schemes.Count -eq 2 -and $data.schemes.name -contains 'Other') 'Scheme merge failed'
    $codex = Get-Content -LiteralPath "$dest/.codex/config.toml" -Raw
    Assert-Test ($codex -match 'gpt-6.1-sol' -and $codex -notmatch 'gpt-6-astra|/Users/|/Applications/|trusted_hash') 'Incorrect Codex configuration'
    Assert-Test ((git config --file "$dest/.gitconfig" credential.helper) -eq 'manager') 'Git credential helper mismatch'
    Assert-Test ((Get-Content "$dest/.ssh/config" -Raw) -notmatch 'UseKeychain|AddKeysToAgent') 'Unexpected SSH settings'
    $tools = Get-Content -Raw -LiteralPath $mise
    Assert-Test ($tools -match 'node\s*=\s*[''"]24[''"]' -and $tools -match 'python\s*=\s*[''"]3\.12[''"]' -and $tools -match 'npm:@google/clasp[''"]\s*=\s*[''"]latest[''"]') 'Local mise choices changed'
    Invoke-TestChezmoi apply
    Invoke-TestChezmoi verify
    Assert-Test (-not (Invoke-TestChezmoi diff --use-builtin-diff)) 'Second apply left a diff'
    Write-Host 'PASS Windows targets, Terminal merge, Codex, Git, SSH, mise and second apply'
    & (Join-Path $PSScriptRoot 'windows-preferences.ps1')

    # Only change HOME and command lookup inside this test process. Never start gh.
    & {
        Set-Variable HOME $dest -Scope Local -Force
        $env:LOCALAPPDATA = Join-Path $dest 'AppData/Local'
        $env:XDG_DATA_HOME = $env:MISE_DATA_DIR = $env:MISE_SHIMS_DIR = $null
        $shims = Join-Path $env:LOCALAPPDATA 'mise/shims'
        New-Item -ItemType Directory -Path $shims | Out-Null
        $testPwsh = (Get-Command pwsh -CommandType Application | Select-Object -First 1).Source
        function Get-Command {
            if ($args[0] -eq 'gh') { return [pscustomobject]@{Source = $testPwsh} }
        }
        . "$dest/$profileName"
        $firstPath = $env:PATH
        . "$dest/$profileName"
        Assert-Test ($env:PATH -eq $firstPath -and ($env:PATH -split [IO.Path]::PathSeparator) -contains $shims) 'Windows mise shims or repeated PATH failed'
        $wrapper = (Microsoft.PowerShell.Core\Get-Command ghro).Source
        Assert-Test ($wrapper -eq (Join-Path $dest '.config/powershell/bin/ghro.ps1')) 'ghro not discoverable'
        New-Item -ItemType Directory "$dest/.config/ghro" | Out-Null
        Set-Content "$dest/.config/ghro/token" 'read-only-fixture'
        $probe = 'if ($env:GH_TOKEN -ne "read-only-fixture" -or $env:GITHUB_TOKEN) {exit 4}; @{ result = "ok" } | ConvertTo-Json -Compress; exit 23'
        $response = ghro -NoProfile -NonInteractive -Command $probe | ConvertFrom-Json
        Assert-Test ($LASTEXITCODE -eq 23 -and $response.result -eq 'ok') 'ghro token, pipeline or exit code failed'
        $diagnostic = ghro -NoProfile -NonInteractive -Command '[Console]::Error.WriteLine("fixture-error"); exit 11' 2>&1
        Assert-Test ($LASTEXITCODE -eq 11 -and "$diagnostic" -match 'fixture-error') 'ghro stderr redirection failed'
        Write-Host 'PASS PowerShell profile and ghro with simulated child'
    }
} finally {
    Remove-Item -LiteralPath $root -Recurse -Force
}

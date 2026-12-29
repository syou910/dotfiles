# Mock-store tests only. No Windows registry calls or elevation are used.
# pwsh -NoProfile -File tests/windows-preferences.ps1
#Requires -Version 7.0
$ErrorActionPreference = 'Stop'
$module = Join-Path (Split-Path $PSScriptRoot -Parent) 'home/dot_config/powershell/WindowsPreferences.psm1'
Import-Module $module -Force
$root = Join-Path ([IO.Path]::GetTempPath()) ("dotfiles-preferences-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $root | Out-Null

function Assert-Preference($Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
}

function New-FixtureStore {
    $fixture = @{ Values = @{}; Writes = 0; Deletes = 0 }
    $store = @{
        Read = {
            param($Path, $Name)
            $id = "$Path|$Name"
            if (-not $fixture.Values.ContainsKey($id)) { return @{ Exists = $false } }
            $fixture.Values[$id] | ConvertTo-Json -Depth 10 | ConvertFrom-Json -AsHashtable
        }.GetNewClosure()
        Write = {
            param($Path, $Name, $Value)
            $fixture.Writes++
            $fixture.Values["$Path|$Name"] = $Value
        }.GetNewClosure()
        Delete = {
            param($Path, $Name)
            $fixture.Deletes++
            $fixture.Values.Remove("$Path|$Name")
        }.GetNewClosure()
    }
    @{ Store = $store; Fixture = $fixture }
}

try {
    foreach ($build in @(19045, 22000, 22631, 26100, 26300)) {
        $test = New-FixtureStore
        $fixture = $test.Fixture
        $store = $test.Store
        $state = Join-Path $root "User-$build.json"
        $definitions = @(Get-WindowsPreferenceDefinitions -Profile User -Build $build)
        Assert-Preference ($definitions.Count -gt 0) "No definitions for supported build $build"
        $first = $definitions[0]
        $firstId = "$($first.Path)|$($first.Name)"
        $fixture.Values[$firstId] = @{ Exists = $true; Kind = 'DWord'; Value = 1 }
        $menu = @($definitions | Where-Object Name -eq 'MenuShowDelay')[0]
        $menuId = "$($menu.Path)|$($menu.Name)"
        $fixture.Values[$menuId] = @{ Exists = $true; Kind = 'String'; Value = '400' }
        $untouchedId = 'HKCU:\Software\Example|Keep'
        $fixture.Values[$untouchedId] = @{ Exists = $true; Kind = 'String'; Value = 'unchanged' }
        $preview = @(Invoke-WindowsPreferencePlan -Build $build -Store $store -StatePath $state)
        Assert-Preference ($preview.Count -gt 0 -and $fixture.Writes -eq 0 -and -not (Test-Path $state)) 'Preview mutated state'
        Invoke-WindowsPreferencePlan -Action Apply -Build $build -Store $store -StatePath $state | Out-Null
        $backup = Get-Content -LiteralPath $state -Raw | ConvertFrom-Json -AsHashtable
        Assert-Preference ($backup.Entries[$firstId].Original.Value -eq 1) 'Original value was not recorded'
        $missingId = "$($definitions[1].Path)|$($definitions[1].Name)"
        Assert-Preference (-not $backup.Entries[$missingId].Original.Exists) 'Missing value was not distinguished from zero'
        $count = $fixture.Writes
        $bytes = [Convert]::ToBase64String([IO.File]::ReadAllBytes($state))
        $stamp = (Get-Item -LiteralPath $state).LastWriteTimeUtc.Ticks
        Invoke-WindowsPreferencePlan -Action Apply -Build $build -Store $store -StatePath $state | Out-Null
        Assert-Preference ($fixture.Writes -eq $count -and $fixture.Deletes -eq 0) 'Second Apply mutated the store'
        Assert-Preference ($stamp -eq (Get-Item -LiteralPath $state).LastWriteTimeUtc.Ticks) 'Second Apply rewrote the backup'
        Assert-Preference ($bytes -eq [Convert]::ToBase64String([IO.File]::ReadAllBytes($state))) 'Second Apply changed the backup'
        Invoke-WindowsPreferencePlan -Action Restore -Build $build -Store $store -StatePath $state | Out-Null
        Assert-Preference ($fixture.Values.Count -eq 3 -and $fixture.Values[$firstId].Value -eq 1) 'Restore did not restore original existence and value'
        Assert-Preference ($fixture.Values[$menuId].Value -ceq '400' -and $fixture.Values[$menuId].Kind -ceq 'String') 'Restore changed a string value or its type'
        Assert-Preference ($fixture.Values[$untouchedId].Value -eq 'unchanged') 'Unmanaged value changed'
        $mutations = $fixture.Writes + $fixture.Deletes
        Invoke-WindowsPreferencePlan -Action Restore -Build $build -Store $store -StatePath $state | Out-Null
        Assert-Preference (($fixture.Writes + $fixture.Deletes) -eq $mutations) 'Second Restore mutated the store'
        Invoke-WindowsPreferencePlan -Action Apply -Build $build -Store $store -StatePath $state | Out-Null
        Assert-Preference ($bytes -eq [Convert]::ToBase64String([IO.File]::ReadAllBytes($state))) 'A later Apply replaced the original backup'
        $fixture.Values[$firstId] = @{ Exists = $true; Kind = 'DWord'; Value = 7 }
        $mutations = $fixture.Writes + $fixture.Deletes
        $rejected = $false
        try { Invoke-WindowsPreferencePlan -Action Restore -Build $build -Store $store -StatePath $state | Out-Null }
        catch { $rejected = $true }
        Assert-Preference ($rejected -and ($fixture.Writes + $fixture.Deletes) -eq $mutations) 'Restore overwrote a later local edit'
        $names = @($definitions | ForEach-Object Name)
        Assert-Preference (($names -contains 'ShellFeedsTaskbarViewMode') -eq ($build -lt 22000)) 'Windows 10 feed setting leaked to Windows 11'
        Assert-Preference (($names -contains 'TaskbarAl') -eq ($build -ge 22000)) 'Windows 11 taskbar setting leaked to Windows 10'
        Assert-Preference (($names -contains 'IsDynamicSearchBoxEnabled') -eq ($build -ge 22621)) 'Search highlight version gate failed'
    }

    foreach ($build in @(18363, 30000)) {
        $test = New-FixtureStore
        $rejected = $false
        try { Invoke-WindowsPreferencePlan -Action Apply -Build $build -Store $test.Store -StatePath (Join-Path $root "unsupported-$build.json") | Out-Null }
        catch { $rejected = $true }
        Assert-Preference ($rejected -and $test.Fixture.Writes -eq 0) 'Unsupported Windows build was modified'
    }

    $test = New-FixtureStore
    $keyboard = @(Get-WindowsPreferenceDefinitions -Profile KeyboardSwap -Build 26100)[0]
    $keyboardId = "$($keyboard.Path)|$($keyboard.Name)"
    $state = Join-Path $root 'KeyboardSwap.json'
    $test.Fixture.Values[$keyboardId] = @{ Exists = $true; Kind = 'Binary'; Value = @(1, 2, 3) }
    $rejected = $false
    try { Invoke-WindowsPreferencePlan -Action Apply -Profile KeyboardSwap -Build 26100 -Store $test.Store -StatePath $state | Out-Null }
    catch { $rejected = $true }
    Assert-Preference ($rejected -and $test.Fixture.Writes -eq 0 -and -not (Test-Path $state)) 'Another keyboard map was overwritten'
    $test.Fixture.Values.Remove($keyboardId)
    Invoke-WindowsPreferencePlan -Action Apply -Profile KeyboardSwap -Build 26100 -Store $test.Store -StatePath $state | Out-Null
    Assert-Preference ($test.Fixture.Values[$keyboardId].Value.Count -eq 24) 'Incorrect scancode mapping'
    Invoke-WindowsPreferencePlan -Action Apply -Profile KeyboardSwap -Build 26100 -Store $test.Store -StatePath $state | Out-Null
    Assert-Preference ($test.Fixture.Writes -eq 1) 'Keyboard map was rewritten on second Apply'
    Invoke-WindowsPreferencePlan -Action Restore -Profile KeyboardSwap -Build 26100 -Store $test.Store -StatePath $state | Out-Null
    Assert-Preference (-not $test.Fixture.Values.ContainsKey($keyboardId)) 'Keyboard mapping was not removed on restore'
    Assert-Preference ($test.Fixture.Deletes -eq 1) 'Keyboard restore did not preserve absence'

    $test = New-FixtureStore
    $state = Join-Path $root 'corrupt.json'
    '[invalid' | Set-Content -LiteralPath $state
    $rejected = $false
    try { Invoke-WindowsPreferencePlan -Action Apply -Build 26100 -Store $test.Store -StatePath $state | Out-Null }
    catch { $rejected = $true }
    Assert-Preference ($rejected -and $test.Fixture.Writes -eq 0) 'Corrupt backup did not stop Apply'

    # A second Apply entered by the store's second Read used to persist a backup
    # that the first Apply then replaced with its stale, incomplete snapshot.
    $test = New-FixtureStore
    $concurrentState = Join-Path $root 'concurrent.json'
    $concurrent = @{ Reads = 0; Attempted = $false; Rejected = $false }
    $originalRead = $test.Store.Read
    $innerStore = $test.Store.Clone()
    $test.Store.Read = {
        param($Path, $Name)
        $concurrent.Reads++
        if ($concurrent.Reads -eq 2) {
            $concurrent.Attempted = $true
            try {
                Invoke-WindowsPreferencePlan -Action Apply -Build 26100 -Store $innerStore -StatePath $concurrentState | Out-Null
            } catch {
                $concurrent.Rejected = $_.Exception.Message -like 'Cannot acquire the preference backup lock.*'
            }
        }
        & $originalRead $Path $Name
    }.GetNewClosure()
    $expectedCount = @(Get-WindowsPreferenceDefinitions -Build 26100).Count
    Invoke-WindowsPreferencePlan -Action Apply -Build 26100 -Store $test.Store -StatePath $concurrentState | Out-Null
    Assert-Preference ($concurrent.Attempted -and $concurrent.Rejected) 'Concurrent Apply was not rejected before reading or changing state'
    $backup = Get-Content -LiteralPath $concurrentState -Raw | ConvertFrom-Json -AsHashtable
    Assert-Preference ($backup.Entries.Count -eq $expectedCount -and $test.Fixture.Writes -eq $expectedCount) 'Concurrent Apply damaged the initial backup'
    Assert-Preference (@($backup.Entries.Values | Where-Object { $_.Original.Exists }).Count -eq 0) 'Concurrent Apply recorded changed values as originals'
    Invoke-WindowsPreferencePlan -Action Restore -Build 26100 -Store $innerStore -StatePath $concurrentState | Out-Null
    Assert-Preference ($test.Fixture.Values.Count -eq 0) 'Lock was not released or concurrent state was not fully restorable'
    # An exception must release the lock as well.
    $state = Join-Path $root 'corrupt.json'
    $lock = [IO.File]::Open("$state.lock", [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    $lock.Dispose()
    Write-Host 'PASS Windows preferences preview, build gates, Apply, reapply, Restore and conflicts with a mock store'
} finally {
    Remove-Item -LiteralPath $root -Recurse -Force
}

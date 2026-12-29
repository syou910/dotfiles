Set-StrictMode -Version Latest

function Test-PreferenceValue($Left, $Right) {
    if ([bool]$Left.Exists -ne [bool]$Right.Exists) { return $false }
    if (-not $Left.Exists) { return $true }
    if ($Left.Kind -ne $Right.Kind) { return $false }
    if ($Left.Kind -in @('Binary', 'MultiString')) {
        return (($Left.Value | ConvertTo-Json -Compress) -ceq ($Right.Value | ConvertTo-Json -Compress))
    }
    return ([string]$Left.Value -ceq [string]$Right.Value)
}

function Get-WindowsPreferenceDefinitions {
    param(
        [ValidateSet('User', 'KeyboardSwap')][string]$Profile = 'User',
        [Parameter(Mandatory)][int]$Build
    )
    $data = Import-PowerShellDataFile (Join-Path $PSScriptRoot 'windows-preferences.psd1')
    @($data[$Profile] | Where-Object { $Build -ge $_.MinBuild -and $Build -le $_.MaxBuild })
}

function New-WindowsRegistryStore {
    if (-not $IsWindows) { throw 'Windows registry access requires Windows.' }
    @{
        Read = {
            param($Path, $Name)
            if (-not (Test-Path -LiteralPath $Path)) { return @{ Exists = $false } }
            $key = Get-Item -LiteralPath $Path -ErrorAction Stop
            try {
                if ($key.GetValueNames() -notcontains $Name) { return @{ Exists = $false } }
                @{ Exists = $true; Kind = $key.GetValueKind($Name).ToString()
                   Value = $key.GetValue($Name, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames) }
            } finally { $key.Dispose() }
        }
        Write = {
            param($Path, $Name, $Value)
            if (-not (Test-Path -LiteralPath $Path)) { New-Item -Path $Path -Force -ErrorAction Stop | Out-Null }
            $data = $Value.Value
            if ($Value.Kind -eq 'Binary') { $data = [byte[]]$data }
            if ($Value.Kind -eq 'MultiString') { $data = [string[]]$data }
            New-ItemProperty -LiteralPath $Path -Name $Name -Value $data -PropertyType $Value.Kind -Force -ErrorAction Stop | Out-Null
        }
        Delete = {
            param($Path, $Name)
            Remove-ItemProperty -LiteralPath $Path -Name $Name -ErrorAction Stop
        }
    }
}

function Invoke-WindowsPreferencePlanCore {
    [CmdletBinding()]
    param(
        [ValidateSet('Preview', 'Apply', 'Restore')][string]$Action = 'Preview',
        [ValidateSet('User', 'KeyboardSwap')][string]$Profile = 'User',
        [Parameter(Mandatory)][int]$Build,
        [Parameter(Mandatory)][hashtable]$Store,
        [Parameter(Mandatory)][string]$StatePath
    )
    $definitions = @(Get-WindowsPreferenceDefinitions -Profile $Profile -Build $Build)
    if (-not $definitions.Count) { throw "No preferences are defined for Windows build $Build." }
    $state = @{ Version = 1; Profile = $Profile; Entries = @{} }
    if (Test-Path -LiteralPath $StatePath) {
        $state = Get-Content -LiteralPath $StatePath -Raw -ErrorAction Stop | ConvertFrom-Json -AsHashtable -ErrorAction Stop
        if ($state.Version -ne 1 -or $state.Profile -ne $Profile -or $state.Entries -isnot [hashtable]) {
            throw 'Unsupported preference backup. Keep it and inspect it before continuing.'
        }
    }
    $plan = @()
    foreach ($definition in $definitions) {
        $id = "$($definition.Path)|$($definition.Name)"
        $current = & $Store.Read $definition.Path $definition.Name
        $desired = @{ Exists = $true; Kind = $definition.Kind; Value = $definition.Value }
        if ($Action -eq 'Restore') {
            if (-not $state.Entries.ContainsKey($id)) { continue }
            $record = $state.Entries[$id]
            $desired = $record.Original
            # Preserve later edits made in Settings or by another keyboard tool.
            if (-not (Test-PreferenceValue $current $record.Applied) -and -not (Test-PreferenceValue $current $desired)) {
                throw "Preference changed after applying. Inspect $id before restoring."
            }
        } elseif ($Profile -eq 'KeyboardSwap' -and $current.Exists -and -not (Test-PreferenceValue $current $desired)) {
            throw 'Another Scancode Map is present. Restore or resolve that mapping before applying the keyboard swap.'
        }
        if (Test-PreferenceValue $current $desired) { continue }
        $plan += @{ Id = $id; Definition = $definition; Current = $current; Desired = $desired }
    }
    if ($Action -eq 'Preview') {
        return @($plan | ForEach-Object { [pscustomobject]@{ Path = $_.Definition.Path; Name = $_.Definition.Name; Previous = $_.Current; Desired = $_.Desired } })
    }
    if (-not $plan.Count) { return }
    if ($Action -eq 'Apply') {
        foreach ($item in $plan) {
            if (-not $state.Entries.ContainsKey($item.Id)) {
                $state.Entries[$item.Id] = @{ Original = $item.Current; Applied = $item.Desired }
            } else {
                $state.Entries[$item.Id].Applied = $item.Desired
            }
        }
        # Persist every original value before the first registry mutation.
        $directory = Split-Path -Parent $StatePath
        if (-not (Test-Path -LiteralPath $directory)) { New-Item -ItemType Directory -Path $directory -Force | Out-Null }
        $temporary = "$StatePath.$([guid]::NewGuid()).tmp"
        try {
            $state | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $temporary -Encoding utf8NoBOM -ErrorAction Stop
            Move-Item -LiteralPath $temporary -Destination $StatePath -Force -ErrorAction Stop
        } finally {
            if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary -ErrorAction Stop }
        }
    }
    foreach ($item in $plan) {
        if ($item.Desired.Exists) {
            & $Store.Write $item.Definition.Path $item.Definition.Name $item.Desired
        } else {
            & $Store.Delete $item.Definition.Path $item.Definition.Name
        }
        [pscustomobject]@{ Action = $Action; Path = $item.Definition.Path; Name = $item.Definition.Name }
    }
}

function Invoke-WindowsPreferencePlan {
    [CmdletBinding()]
    param(
        [ValidateSet('Preview', 'Apply', 'Restore')][string]$Action = 'Preview',
        [ValidateSet('User', 'KeyboardSwap')][string]$Profile = 'User',
        [Parameter(Mandatory)][int]$Build,
        [Parameter(Mandatory)][hashtable]$Store,
        [Parameter(Mandatory)][string]$StatePath
    )
    $parameters = @{ Action = $Action; Profile = $Profile; Build = $Build; Store = $Store
                     StatePath = [IO.Path]::GetFullPath($StatePath) }
    if ($Action -eq 'Preview') {
        return Invoke-WindowsPreferencePlanCore @parameters
    }
    $directory = Split-Path -Parent $parameters.StatePath
    if (-not (Test-Path -LiteralPath $directory)) {
        New-Item -ItemType Directory -Path $directory -Force -ErrorAction Stop | Out-Null
    }
    $lock = $null
    try {
        try {
            $lock = [IO.File]::Open("$($parameters.StatePath).lock", [IO.FileMode]::OpenOrCreate,
                                    [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
        } catch {
            throw "Cannot acquire the preference backup lock. Another Apply or Restore may be running for $($parameters.StatePath)."
        }
        # The lock covers the first state read, backup persistence and every mutation.
        Invoke-WindowsPreferencePlanCore @parameters
    } finally {
        if ($null -ne $lock) { $lock.Dispose() }
        # Keep the lock file so another process cannot open a replacement inode.
    }
}

Export-ModuleMember -Function Get-WindowsPreferenceDefinitions, New-WindowsRegistryStore, Invoke-WindowsPreferencePlan

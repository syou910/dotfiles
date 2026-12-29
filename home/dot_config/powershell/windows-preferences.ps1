#Requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Preview', 'Apply', 'Restore')][string]$Action = 'Preview',
    [ValidateSet('User', 'KeyboardSwap')][string]$Profile = 'User'
)
$ErrorActionPreference = 'Stop'
if (-not $IsWindows) { throw 'Windows preferences can only be used on Windows.' }
Import-Module (Join-Path $PSScriptRoot 'WindowsPreferences.psm1') -Force
$build = [Environment]::OSVersion.Version.Build
if ($Profile -eq 'KeyboardSwap' -and $Action -ne 'Preview') {
    $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'KeyboardSwap Apply and Restore require an explicitly opened administrator PowerShell.'
    }
}
$state = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) "dotfiles/preferences/$Profile.json"
Invoke-WindowsPreferencePlan -Action $Action -Profile $Profile -Build $build -Store (New-WindowsRegistryStore) -StatePath $state
if ($Action -ne 'Preview') {
    if ($Profile -eq 'KeyboardSwap') { Write-Host 'Restart Windows to use the updated keyboard map.' }
    else { Write-Host 'Sign out and back in for the Windows shell to reload these preferences.' }
}

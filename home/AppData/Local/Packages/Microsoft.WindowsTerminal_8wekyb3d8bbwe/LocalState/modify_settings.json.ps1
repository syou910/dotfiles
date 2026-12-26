# chezmoi modify_ script for Windows Terminal settings.json
# Applies Iceberg color scheme, JetBrains Mono font, and Ghostty-like translucency
# while preserving machine-specific profiles (WSL, keybindings, etc.) and key order.
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding  = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

function Set-JsonProp($Obj, [string]$Name, $Value) {
    if ($Obj.PSObject.Properties[$Name]) {
        $Obj.$Name = $Value
    } else {
        $Obj | Add-Member -MemberType NoteProperty -Name $Name -Value $Value
    }
}

$raw = [Console]::In.ReadToEnd()
if ([string]::IsNullOrWhiteSpace($raw)) {
    $data = [PSCustomObject]@{}
} else {
    $data = $raw | ConvertFrom-Json
}

if (-not $data.PSObject.Properties['profiles'] -or $null -eq $data.profiles) {
    Set-JsonProp $data 'profiles' ([PSCustomObject]@{})
}
if (-not $data.profiles.PSObject.Properties['defaults'] -or $null -eq $data.profiles.defaults) {
    Set-JsonProp $data.profiles 'defaults' ([PSCustomObject]@{})
}

$defaults = $data.profiles.defaults
Set-JsonProp $defaults 'colorScheme' 'Iceberg'
Set-JsonProp $defaults 'opacity' 85
Set-JsonProp $defaults 'useAcrylic' $true

if (-not $defaults.PSObject.Properties['font'] -or $null -eq $defaults.font) {
    Set-JsonProp $defaults 'font' ([PSCustomObject]@{})
}
Set-JsonProp $defaults.font 'face' 'JetBrains Mono'
Set-JsonProp $defaults.font 'size' 12

$iceberg = [PSCustomObject]@{
    background          = '#161821'
    black               = '#161821'
    blue                = '#84A0C6'
    brightBlack         = '#6B7089'
    brightBlue          = '#91ACD1'
    brightCyan          = '#95C4CE'
    brightGreen         = '#C0CA8E'
    brightPurple        = '#ADA0D3'
    brightRed           = '#E98989'
    brightWhite         = '#D2D4DE'
    brightYellow        = '#E9B189'
    cursorColor         = '#C6C8D1'
    cyan                = '#89B8C2'
    foreground          = '#C6C8D1'
    green               = '#B4BE82'
    name                = 'Iceberg'
    purple              = '#A093C7'
    red                 = '#E27878'
    selectionBackground = '#272C42'
    white               = '#C6C8D1'
    yellow              = '#E2A478'
}

if (-not $data.PSObject.Properties['schemes'] -or $null -eq $data.schemes) {
    Set-JsonProp $data 'schemes' @($iceberg)
} else {
    $schemes = [System.Collections.Generic.List[object]]::new()
    $updated = $false
    foreach ($scheme in $data.schemes) {
        if ($scheme.name -eq 'Iceberg') {
            $schemes.Add($iceberg)
            $updated = $true
        } else {
            $schemes.Add($scheme)
        }
    }
    if (-not $updated) {
        $schemes.Add($iceberg)
    }
    Set-JsonProp $data 'schemes' @($schemes)
}

$json = $data | ConvertTo-Json -Depth 20
[Console]::Out.Write($json + "`n")

# PowerShell 7 profile (managed by chezmoi)
[Console]::InputEncoding  = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

# PowerShell discovers ghro.ps1 here, including when PATHEXT omits .PS1.
$ghroBin = Join-Path $PSScriptRoot 'bin'
if (($env:PATH -split [System.IO.Path]::PathSeparator) -notcontains $ghroBin) {
    $env:PATH = $ghroBin + [System.IO.Path]::PathSeparator + $env:PATH
}
# User commands and mise shims are available even before the first prompt.
$miseShims = if ($env:MISE_SHIMS_DIR) { $env:MISE_SHIMS_DIR }
    elseif ($env:MISE_DATA_DIR) { Join-Path $env:MISE_DATA_DIR 'shims' }
    elseif ($env:XDG_DATA_HOME) { Join-Path $env:XDG_DATA_HOME 'mise/shims' }
    elseif ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA 'mise/shims' }
    else { Join-Path $HOME 'AppData/Local/mise/shims' }
foreach ($directory in @((Join-Path $HOME '.local/bin'), $miseShims)) {
    if ((Test-Path -LiteralPath $directory -PathType Container) -and
        ($env:PATH -split [System.IO.Path]::PathSeparator) -notcontains $directory) {
        $env:PATH = $directory + [System.IO.Path]::PathSeparator + $env:PATH
    }
}

# Let our pure prompt render Python virtualenv instead of venv's activate.ps1
$env:VIRTUAL_ENV_DISABLE_PROMPT = '1'

# Iceberg palette for PSReadLine (matches Mac fish + Ghostty Iceberg theme)
if (Get-Module -Name PSReadLine) {
    Set-PSReadLineOption -Colors @{
        Command                = '#84a0c6'
        Comment                = '#6b7089'
        ContinuationPrompt     = '#6b7089'
        Default                = '#c6c8d1'
        Emphasis               = '#e2a478'
        Error                  = '#e27878'
        InlinePrediction       = '#6b7089'
        Keyword                = '#a093c7'
        ListPrediction         = '#89b8c2'
        ListPredictionSelected = "`e[48;2;39;44;66m"
        Member                 = '#c6c8d1'
        Number                 = '#ada0d3'
        Operator               = '#c6c8d1'
        Parameter              = '#89b8c2'
        Selection              = "`e[48;2;39;44;66m"
        String                 = '#b4be82'
        Type                   = '#e2a478'
        Variable               = '#89b8c2'
    }
}

# Pure prompt (Iceberg color scheme, matching home/dot_config/fish/conf.d/pure.fish & iceberg.fish)
$script:PureFreshSession = $true
$script:PureLastHistoryId = 0
$script:PureHasGit = [bool](Get-Command git -ErrorAction SilentlyContinue)

$script:PureColors = @{
    Primary = "`e[38;2;132;160;198m" # #84a0c6 blue
    Info    = "`e[38;2;137;184;194m" # #89b8c2 cyan
    Mute    = "`e[38;2;107;112;137m" # #6b7089 brblack
    Success = "`e[38;2;173;160;211m" # #ada0d3 magenta
    Danger  = "`e[38;2;226;120;120m" # #e27878 red
    Warning = "`e[38;2;226;164;120m" # #e2a478 yellow
    Reset   = "`e[0m"
}

function script:Find-PureGitRoot([string]$Path) {
    $dir = $Path
    while ($dir) {
        if (Test-Path -LiteralPath (Join-Path $dir '.git')) {
            return $dir
        }
        $parent = Split-Path -Path $dir -Parent
        if (-not $parent -or $parent -eq $dir) { break }
        $dir = $parent
    }
    return $null
}

function script:Format-PureDirectory([string]$Path, [int]$MaxLength) {
    $homePath = $HOME.TrimEnd('\', '/')
    $display = $Path
    if ($display.Equals($homePath, [System.StringComparison]::OrdinalIgnoreCase)) {
        $display = '~'
    } elseif ($display.StartsWith("$homePath\", [System.StringComparison]::OrdinalIgnoreCase) -or
              $display.StartsWith("$homePath/", [System.StringComparison]::OrdinalIgnoreCase)) {
        $display = '~' + $display.Substring($homePath.Length)
    }
    $display = $display.Replace('\', '/')

    if ($MaxLength -gt 0 -and $display.Length -gt $MaxLength) {
        $parts = $display.Split('/')
        if ($parts.Count -gt 1) {
            for ($i = 0; $i -lt $parts.Count - 1; $i++) {
                $seg = $parts[$i]
                if ($seg -eq '' -or $seg -eq '~' -or $seg -match '^[A-Za-z]:$') { continue }
                if ($seg.StartsWith('.') -and $seg.Length -gt 2) {
                    $parts[$i] = $seg.Substring(0, 2)
                } elseif ($seg.Length -gt 1) {
                    $parts[$i] = $seg.Substring(0, 1)
                }
            }
            $display = $parts -join '/'
        }
    }
    return $display
}

function script:Format-PureDuration([double]$TotalSeconds, [int]$ThresholdSeconds = 5) {
    if ($TotalSeconds -lt $ThresholdSeconds) { return '' }
    $ms = [long][Math]::Floor($TotalSeconds * 1000)
    $parts = [System.Collections.Generic.List[string]]::new()
    $days = [long][Math]::Floor($ms / 86400000)
    if ($days -gt 0) { $parts.Add("${days}d") }
    $hours = [long][Math]::Floor(($ms / 3600000) % 24)
    if ($hours -gt 0) { $parts.Add("${hours}h") }
    $minutes = [long][Math]::Floor(($ms / 60000) % 60)
    if ($minutes -gt 0) { $parts.Add("${minutes}m") }
    $seconds = [long][Math]::Floor(($ms / 1000) % 60)
    if ($seconds -ge $ThresholdSeconds -or ($parts.Count -gt 0 -and $seconds -gt 0)) {
        $parts.Add("${seconds}s")
    }
    return ($parts -join ' ')
}

function script:Get-PureGitPrompt {
    if (-not $script:PureHasGit) { return @{ Text = ''; Width = 0 } }
    $providerPath = $ExecutionContext.SessionState.Path.CurrentFileSystemLocation.ProviderPath
    if (-not (Find-PureGitRoot $providerPath)) { return @{ Text = ''; Width = 0 } }

    $inside = git rev-parse --is-inside-work-tree 2>$null
    if ($LASTEXITCODE -ne 0 -or $inside -ne 'true') { return @{ Text = ''; Width = 0 } }

    $branch = git symbolic-ref --short HEAD 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $branch) {
        $branch = git name-rev --name-only HEAD 2>$null
    }
    if (-not $branch) { return @{ Text = ''; Width = 0 } }

    $c = $script:PureColors
    $sb = [System.Text.StringBuilder]::new()
    $width = 0

    [void]$sb.Append($c.Mute).Append($branch)
    $width += $branch.Length

    $porcelain = git status --porcelain --ignore-submodules 2>$null
    if ($porcelain) {
        [void]$sb.Append('*')
        $width += 1
    }

    $stashCount = git rev-list --walk-reflogs --count refs/stash 2>$null
    if ($LASTEXITCODE -eq 0 -and ([int]$stashCount) -gt 0) {
        [void]$sb.Append($c.Info).Append(' ≡')
        $width += 2
    }

    $upstream = git rev-parse --abbrev-ref '@{upstream}' 2>$null
    if ($LASTEXITCODE -eq 0 -and $upstream -and $upstream -ne '@{upstream}') {
        $counts = (git rev-list --left-right --count 'HEAD...@{upstream}' 2>$null) -split '\s+'
        if ($counts.Count -ge 2) {
            $ahead = [int]$counts[0]
            $behind = [int]$counts[1]
            $arrows = ''
            if ($ahead -gt 0) { $arrows += '⇡' }
            if ($behind -gt 0) { $arrows += '⇣' }
            if ($arrows) {
                [void]$sb.Append(' ').Append($c.Info).Append($arrows)
                $width += 1 + $arrows.Length
            }
        }
    }

    return @{ Text = $sb.ToString(); Width = $width }
}

if (-not (Get-Variable -Name PurePromptInstalled -Scope Script -ErrorAction SilentlyContinue) -and
    -not (Get-Command _mise_hook -CommandType Function -ErrorAction SilentlyContinue)) {
function global:prompt {
    $lastOk = $?
    $savedExitCode = $global:LASTEXITCODE
    $c = $script:PureColors

    $isFresh = $script:PureFreshSession
    $script:PureFreshSession = $false

    # Command duration (only when a new history item ran >= 5s)
    $durationText = ''
    $durationWidth = 0
    $lastHist = Get-History -Count 1 -ErrorAction SilentlyContinue
    if ($lastHist -and $lastHist.Id -ne $script:PureLastHistoryId) {
        $script:PureLastHistoryId = $lastHist.Id
        if ($null -ne $lastHist.Duration) {
            $dur = Format-PureDuration $lastHist.Duration.TotalSeconds 5
            if ($dur) {
                $durationText = "$($c.Warning)$dur"
                $durationWidth = $dur.Length
            }
        }
    }

    # SSH user@host
    $sshText = ''
    $sshWidth = 0
    if ($env:SSH_CONNECTION) {
        $sshPlain = "$($env:USERNAME)@$([System.Net.Dns]::GetHostName())"
        $sshText = "$($c.Mute)$sshPlain"
        $sshWidth = $sshPlain.Length
    }

    # Git status
    $git = Get-PureGitPrompt

    # Compute available width for current directory (matching pure)
    $rightWidth = 0
    foreach ($w in @($git.Width, $sshWidth, $durationWidth)) {
        if ($w -gt 0) { $rightWidth += $w + 1 }
    }
    $termWidth = 0
    try { $termWidth = $Host.UI.RawUI.WindowSize.Width } catch {}
    $maxDirWidth = if ($termWidth -gt 0) { [Math]::Max(1, $termWidth - $rightWidth - 1) } else { 0 }

    $currentPath = $ExecutionContext.SessionState.Path.CurrentLocation.Path
    $folder = Format-PureDirectory $currentPath $maxDirWidth

    # Update terminal window title
    try { $Host.UI.RawUI.WindowTitle = "$folder - pwsh" } catch {}

    # Line 1: directory [git] [ssh] [duration]
    $line1Parts = [System.Collections.Generic.List[string]]::new()
    $line1Parts.Add("$($c.Primary)$folder")
    if ($git.Text) { $line1Parts.Add($git.Text) }
    if ($sshText) { $line1Parts.Add($sshText) }
    if ($durationText) { $line1Parts.Add($durationText) }

    # Line 2: [virtualenv] [aws_profile] ❯
    $line2Parts = [System.Collections.Generic.List[string]]::new()

    $venv = if ($env:VIRTUAL_ENV_PROMPT) {
        $env:VIRTUAL_ENV_PROMPT.Trim()
    } elseif ($env:VIRTUAL_ENV) {
        Split-Path -Path $env:VIRTUAL_ENV -Leaf
    } elseif ($env:CONDA_DEFAULT_ENV) {
        Split-Path -Path $env:CONDA_DEFAULT_ENV -Leaf
    } else {
        ''
    }
    if ($venv) { $line2Parts.Add("$($c.Mute)$venv") }

    $aws = if ($env:AWS_VAULT) {
        $env:AWS_VAULT
    } elseif ($env:AWS_PROFILE -and $env:AWS_PROFILE -ne 'default') {
        $env:AWS_PROFILE
    } else {
        ''
    }
    if ($aws) { $line2Parts.Add("$($c.Warning)$aws") }

    $symbolColor = if ($isFresh -or $lastOk) { $c.Success } else { $c.Danger }
    $line2Parts.Add("${symbolColor}❯$($c.Reset)")

    $prefix = if ($isFresh) { '' } else { "`n" }
    $global:LASTEXITCODE = $savedExitCode

    return "${prefix}$($line1Parts -join ' ')$($c.Reset)`n$($line2Parts -join ' ') "
}
$script:PurePromptInstalled = $true
}

# zoxide (cd replacement)
if ((Get-Command zoxide -ErrorAction SilentlyContinue) -and
    -not (Get-Variable -Name DotfilesZoxideInitialized -Scope Script -ErrorAction SilentlyContinue)) {
    Invoke-Expression (& { (zoxide init powershell | Out-String) })
    $script:DotfilesZoxideInitialized = $true
}

# mise (runtime manager)
if ((Get-Command mise -ErrorAction SilentlyContinue) -and
    -not (Get-Command _mise_hook -CommandType Function -ErrorAction SilentlyContinue)) {
    Invoke-Expression (& { (mise activate pwsh | Out-String) })
}

# eza helpers
if (Get-Command eza -ErrorAction SilentlyContinue) {
    function ll { eza -la --git @args }
    function lt { eza --tree @args }
}

# GitHub CLI wrapper using a dedicated read-only PAT.
# The token file is local to this machine and is never managed by chezmoi.
$fromPowerShell = -not [string]::IsNullOrEmpty($MyInvocation.Line)
function Write-GhroError([string]$message) {
    if ($fromPowerShell) {
        # Respect 2> and 2>&1 in callers without turning gh's status into a throw.
        Write-Error -Message $message -ErrorAction Continue
    } else {
        [Console]::Error.WriteLine($message)
    }
}

$tokenDirectory = Join-Path $HOME '.config/ghro'
$tokenFile = Join-Path $tokenDirectory 'token'
try {
    $token = [System.IO.File]::ReadAllText($tokenFile).Trim()
    if ([string]::IsNullOrEmpty($token) -or $token -match '\s') {
        throw 'Invalid token file'
    }
} catch {
    Write-GhroError "ghro: cannot read a non-empty, single-line token from $tokenFile"
    exit 1
}

$gh = Get-Command gh -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $gh) {
    Write-GhroError 'ghro: gh executable was not found in PATH'
    exit 127
}

$startInfo = [System.Diagnostics.ProcessStartInfo]::new()
$startInfo.FileName = $gh.Source
$startInfo.UseShellExecute = $false
foreach ($argument in $args) {
    $startInfo.ArgumentList.Add([string]$argument)
}
# Changes here affect only the child process, including during concurrent calls.
$startInfo.Environment['GH_TOKEN'] = $token
$startInfo.Environment.Remove('GH_ENTERPRISE_TOKEN') | Out-Null
$startInfo.Environment.Remove('GITHUB_TOKEN') | Out-Null
$startInfo.Environment.Remove('GITHUB_ENTERPRISE_TOKEN') | Out-Null
$startInfo.Environment['GH_HOST'] = 'github.com'
$startInfo.Environment['GH_CONFIG_DIR'] = $tokenDirectory
$startInfo.Environment['GH_PROMPT_DISABLED'] = '1'

# A native invocation inherits stdin. PowerShell pipelines carry objects, so
# pipe those as lines when called from a PowerShell pipeline.
$startInfo.RedirectStandardInput = $MyInvocation.ExpectingInput
$startInfo.RedirectStandardOutput = $fromPowerShell
$startInfo.RedirectStandardError = $fromPowerShell
$process = $null
try {
    $process = [System.Diagnostics.Process]::Start($startInfo)
    if ($fromPowerShell) {
        # Drain both streams while input is forwarded to avoid full-pipe deadlocks.
        $stdoutTask = $process.StandardOutput.ReadToEndAsync()
        $stderrTask = $process.StandardError.ReadToEndAsync()
    }
    if ($startInfo.RedirectStandardInput) {
        try {
            foreach ($item in $input) {
                $process.StandardInput.WriteLine([string]$item)
            }
        } finally {
            $process.StandardInput.Close()
        }
    }
    $process.WaitForExit()
    $code = $process.ExitCode
    if ($fromPowerShell) {
        $stdout = $stdoutTask.GetAwaiter().GetResult()
        $stderr = $stderrTask.GetAwaiter().GetResult()
    }
} catch {
    Write-GhroError 'ghro: failed to run gh'
    exit 1
} finally {
    if ($process) { $process.Dispose() }
}
if ($fromPowerShell) {
    # Return lines through PowerShell so assignment and downstream cmdlets work.
    $reader = [System.IO.StringReader]::new($stdout)
    try {
        while ($null -ne ($line = $reader.ReadLine())) {
            Write-Output $line
        }
    } finally {
        $reader.Dispose()
    }
    if ($stderr) { Write-GhroError $stderr.TrimEnd("`r", "`n") }
}
exit $code

$p = Join-Path $HOME '.config\powershell\profile.ps1'
if (Test-Path $p) { . $p }

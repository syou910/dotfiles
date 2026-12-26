# PowerShell 7 profile (managed by chezmoi)
[Console]::InputEncoding  = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

# zoxide (cd replacement)
if (Get-Command zoxide -ErrorAction SilentlyContinue) {
    Invoke-Expression (& { (zoxide init powershell | Out-String) })
}

# mise (runtime manager)
if (Get-Command mise -ErrorAction SilentlyContinue) {
    Invoke-Expression (& { (mise activate pwsh | Out-String) })
}

# eza helpers
if (Get-Command eza -ErrorAction SilentlyContinue) {
    function ll { eza -la --git @args }
    function lt { eza --tree @args }
}

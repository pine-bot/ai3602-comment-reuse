param(
    [switch]$CheckOnly,
    [switch]$Independent,
    [string]$Python = 'python',
    [string]$OutputRoot
)

$ErrorActionPreference = 'Stop'
$previousYoutubeKey = $env:YOUTUBE_API_KEY
$previousPythonEncoding = $env:PYTHONIOENCODING
$enteredYoutubeKey = $null
try {
    Write-Host 'Creator sample v4: clipboard input, no password-box pasting.'
    Write-Host '1. Leave this window open and copy your API key from Google Cloud.'
    Write-Host '2. Return here and press Enter only. Do NOT press Ctrl+V.'
    Write-Host 'The script will read the clipboard locally; the key is not printed or saved.'
    $confirmation = Read-Host 'Press Enter after copying the key, or Ctrl+C to cancel' -AsSecureString
    $confirmation.Dispose()
    try {
        $enteredYoutubeKey = [string](Get-Clipboard -Raw -ErrorAction Stop)
    } catch {
        Write-Host 'Could not read clipboard text. No API requests made.' -ForegroundColor Yellow
        return
    }
    $enteredYoutubeKey = $enteredYoutubeKey.Trim().Trim([char]0xFEFF, [char]0x200B)
    if ($enteredYoutubeKey -cnotmatch '^[A-Za-z0-9_-]{20,200}$') {
        Write-Host 'Clipboard does not contain a plain API key. Start this script again first, then copy only the key when prompted. No API requests made.' -ForegroundColor Yellow
        return
    }
    $env:YOUTUBE_API_KEY = $enteredYoutubeKey
    $env:PYTHONIOENCODING = 'utf-8'
    if ($CheckOnly) {
        Write-Host 'Clipboard input format accepted. Check-only mode: no API requests made.'
        return
    }
    $collectorArguments = @((Join-Path $PSScriptRoot 'collect_youtube.py'), '--use-env-key')
    if ($Independent) {
        $collectorArguments += '--independent'
    }
    if ($OutputRoot) {
        $collectorArguments += @('--output-root', $OutputRoot)
    }
    & $Python @collectorArguments
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Collection stopped. The diagnostic above and saved logs describe the failure; do not share your API key.' -ForegroundColor Yellow
    }
} finally {
    $env:YOUTUBE_API_KEY = $previousYoutubeKey
    $env:PYTHONIOENCODING = $previousPythonEncoding
    Remove-Variable previousYoutubeKey,previousPythonEncoding,enteredYoutubeKey,confirmation,collectorArguments -ErrorAction SilentlyContinue
}

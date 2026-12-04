param(
    [string]$Token = '',
    [string]$Source = '',
    [string]$InstallRoot = 'D:\ComfyUI',
    [string]$Pythonw = 'D:\envs\ComfyUI\pythonw.exe',
    [string]$TaskName = 'LPortNodeDaemon'
)

$ErrorActionPreference = 'Stop'
if (-not $Source) {
    $Source = Join-Path $PSScriptRoot 'lport_node_daemon.py'
}
if (-not (Test-Path -LiteralPath $Source)) {
    throw "找不到守护进程源文件: $Source"
}
if (-not (Test-Path -LiteralPath $InstallRoot)) {
    throw "找不到 ComfyUI 目录: $InstallRoot"
}
if (-not (Test-Path -LiteralPath $Pythonw)) {
    throw "找不到 pythonw.exe: $Pythonw"
}

$target = Join-Path $InstallRoot 'lport_node_daemon.py'
Copy-Item -LiteralPath $Source -Destination $target -Force

$tokenFile = Join-Path $InstallRoot 'lport_node_token.txt'
if ($Token) {
    if (Test-Path -LiteralPath $tokenFile) {
        icacls $tokenFile /grant:r "$($env:USERNAME):(F)" | Out-Null
    }
    Set-Content -LiteralPath $tokenFile -Value $Token.Trim() -Encoding ascii
    icacls $tokenFile /inheritance:r /grant:r "$($env:USERNAME):(R)" | Out-Null
}

$startup = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup'
$shortcutPath = Join-Path $startup "$TaskName.lnk"
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $Pythonw
$shortcut.Arguments = "`"$target`""
$shortcut.WorkingDirectory = $InstallRoot
$shortcut.WindowStyle = 7
$shortcut.Save()

$daemonReady = $false
try {
    $probe = Invoke-WebRequest -Uri 'http://127.0.0.1:5055/health' -UseBasicParsing -TimeoutSec 2
    $daemonReady = ($probe.StatusCode -eq 200)
} catch {
    $daemonReady = $false
}
if (-not $daemonReady) {
    Start-Process -FilePath $Pythonw -ArgumentList "`"$target`"" -WorkingDirectory $InstallRoot -WindowStyle Hidden
}

Write-Output "installed=$target"
Write-Output "startup=$shortcutPath"
Write-Output "daemon_ready=$daemonReady"

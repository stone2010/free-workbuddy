<#
.SYNOPSIS
    注册或卸载 WorkBuddy 自动领取的 Windows 计划任务。

.DESCRIPTION
    默认行为：
      - 每天 00:05 起每 2 小时运行一次（00:05 / 02:00 / 04:00 ... 22:00）
      - 登录后延迟 2 分钟补跑一次
      - 用 pythonw.exe 静默运行，不弹黑框；错过时间（关机 / 睡眠）后尽快补跑

    只影响当前用户，不需要管理员权限。

.EXAMPLE
    .\install_task.ps1
    .\install_task.ps1 -EveryHours 4
    .\install_task.ps1 -PythonPath "C:\Python311\pythonw.exe"
    .\install_task.ps1 -Uninstall
#>
[CmdletBinding()]
param(
    [string]$TaskName = "WorkBuddyDailyCheckin",
    [ValidateRange(1, 24)]
    [int]$EveryHours = 2,
    [string]$PythonPath = "",
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path

if ($Uninstall) {
    $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($existing) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "已卸载计划任务：$TaskName"
    } else {
        Write-Host "计划任务不存在：$TaskName"
    }
    return
}

if (-not $PythonPath) {
    $cmd = Get-Command "pythonw.exe" -ErrorAction SilentlyContinue
    if (-not $cmd) {
        $py = Get-Command "python.exe" -ErrorAction SilentlyContinue
        if ($py) {
            $candidate = Join-Path (Split-Path -Parent $py.Source) "pythonw.exe"
            if (Test-Path $candidate) { $cmd = Get-Item $candidate }
        }
    }
    if (-not $cmd) {
        throw "未找到 pythonw.exe，请用 -PythonPath 指定完整路径（例如 C:\Python311\pythonw.exe）"
    }
    $PythonPath = $cmd.Source
}
if (-not (Test-Path $PythonPath)) { throw "找不到 Python 可执行文件：$PythonPath" }

$ScriptPath = Join-Path $ProjectDir "checkin_once.py"
if (-not (Test-Path $ScriptPath)) { throw "找不到 checkin_once.py：$ScriptPath" }

$Action = New-ScheduledTaskAction -Execute $PythonPath -Argument "`"$ScriptPath`"" -WorkingDirectory $ProjectDir

$Base = (Get-Date).Date
$Triggers = @()
for ($h = 0; $h -lt 24; $h += $EveryHours) {
    if ($h -eq 0) {
        $At = $Base.AddMinutes(5)
    } else {
        $At = $Base.AddHours($h)
    }
    $Triggers += New-ScheduledTaskTrigger -Daily -At $At
}
$LogonTrigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$LogonTrigger.Delay = "PT2M"
$Triggers += $LogonTrigger

$Settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Triggers -Settings $Settings `
    -Description "WorkBuddy 自动领取积分：登录后与每 $EveryHours 小时检查一次，已签到则跳过" -Force | Out-Null

Write-Host "已注册计划任务：$TaskName"
Write-Host "  运行程序：$PythonPath `"$ScriptPath`""
Write-Host "  触发时间：00:05 起每 $EveryHours 小时一次，登录后 2 分钟补跑一次"

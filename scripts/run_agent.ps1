# 目标机(Windows/VM)一键部署:装依赖 + 启动 HTTP agent
# 用法(在项目根目录,管理员 PowerShell):
#   ./scripts/run_agent.ps1 -Token "你的强令牌" [-BindHost 0.0.0.0] [-Port 8765]
param(
    [Parameter(Mandatory = $true)][string]$Token,
    [string]$BindHost = "0.0.0.0",
    [int]$Port = 8765
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)  # 切到项目根(让 agent 包可导入)

python -m pip install -q -r requirements.txt

$env:RBA_TOKEN = $Token
$env:PYTHONUTF8 = "1"
Write-Host "启动 agent: http://${BindHost}:${Port}/mcp  (Bearer 令牌已设)" -ForegroundColor Green
python -m agent.main --transport http --host $BindHost --port $Port --allow-remote

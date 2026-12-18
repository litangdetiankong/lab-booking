# 一键启动：MySQL(3306) + model_server(8101) + 业务后端(8000)
# 幂等：已监听的端口跳过；进程分离运行，关闭窗口不影响服务。
# 机器相关路径（本机安装位置）在头部变量修改；数据目录 D:\mysql-booking 与本仓库无关时自行调整。
$ErrorActionPreference = 'Stop'
$MySqlBin  = 'D:\mysql\bin\mysqld.exe'
$MySqlIni  = 'D:\mysql-booking\my.ini'

function Test-Port([int]$Port) {
    (Test-NetConnection -ComputerName 127.0.0.1 -Port $Port -InformationLevel Quiet -WarningAction SilentlyContinue)
}

if (-not (Test-Port 3306)) {
    Start-Process -FilePath $MySqlBin -ArgumentList "--defaults-file=`"$MySqlIni`"", '--console' -WindowStyle Hidden
    Start-Sleep 8
    Write-Host 'MySQL started (3306)'
} else { Write-Host 'MySQL already running (3306)' }

if (-not (Test-Port 8101)) {
    Start-Process -FilePath "$PSScriptRoot\ml\.venv\Scripts\python.exe" `
        -ArgumentList '-m', 'uvicorn', 'model_server:app', '--host', '127.0.0.1', '--port', '8101' `
        -WorkingDirectory "$PSScriptRoot\ml" -WindowStyle Minimized
    Start-Sleep 25
    Write-Host 'model_server started (8101, first request warms up ~20s)'
} else { Write-Host 'model_server already running (8101)' }

if (-not (Test-Port 8000)) {
    Start-Process -FilePath "$PSScriptRoot\server\.venv\Scripts\python.exe" `
        -ArgumentList '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000' `
        -WorkingDirectory "$PSScriptRoot\server" -WindowStyle Minimized
    Start-Sleep 12
    Write-Host 'lab-booking started (8000)'
} else { Write-Host 'lab-booking already running (8000)' }

Start-Sleep 2
foreach ($p in 3306, 8101, 8000) {
    Write-Host ("port {0}: {1}" -f $p, $(if (Test-Port $p) { 'online' } else { 'NOT RESPONDING' }))
}
Write-Host 'backend docs: http://127.0.0.1:8000/docs ; admin / 123456'
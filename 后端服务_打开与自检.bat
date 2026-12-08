@echo off
chcp 65001 >nul
title ICT Campus Agent Backend (server 2407-70)
cd /d "%~dp0"
echo ============================================================
echo   Campus Agent Backend  ==  real-data backend, deployed on
echo   server 2407-70   workspace: /home/zhangjunkai/work/ict-campus-agent
echo ============================================================
echo.
echo [1/2] Open the system UI in browser:  http://100.96.0.100:21035/
echo       先看到登录页，用下面的账号登录后再进各功能页
start "" "http://100.96.0.100:21035/"
echo.
echo       演示账号（密码在服务器 ~/work/ict-campus-agent/初始账号.txt）：
echo         学生    2535102030243
echo         管理员  houqin
echo.
echo [2/2] End-to-end self check (logs in first, then walks every
echo       link: access control -^> login -^> business -^> UI -^> logout;
echo       non-zero exit code = something failed)
echo ------------------------------------------------------------
set "ACC=2535102030243"
set /p ACC=Login account (Enter = 2535102030243, hq = houqin): 
if /i "%ACC%"=="hq" set "ACC=houqin"
python -m backend.cli check --http http://100.96.0.100:21035 --user %ACC% --ask-password
echo ------------------------------------------------------------
echo.
echo Ops (SSH to the server first):
echo    systemctl --user status  campus-agent    -- state
echo    systemctl --user restart campus-agent    -- restart after code change
echo    journalctl --user -u campus-agent -f     -- live logs
echo    python3 -m backend.cli user list         -- accounts on the server
echo.
pause

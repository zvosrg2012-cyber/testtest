@echo off
title VPNKeys Bridge (Xray + GitHub Subscription)
cd /d "%~dp0"
if not exist "xray.exe" (
    echo [1/2] Скачивание официального Xray-core с GitHub...
    powershell -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://github.com/XTLS/Xray-core/releases/latest/download/Xray-windows-64.zip' -OutFile 'xray.zip'; Expand-Archive -Path 'xray.zip' -DestinationPath '.' -Force; Remove-Item 'xray.zip'"
)
echo [2/2] Запуск локального VPN-шлюза...
python bridge.py
pause

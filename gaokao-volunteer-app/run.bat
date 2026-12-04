@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动高考志愿填报助手 v3.11.0 ...
"D:\ruanjian\python\python3.13\python.exe" main.py
if errorlevel 1 (
    echo.
    echo 启动失败，请将错误信息反馈。
    pause
)
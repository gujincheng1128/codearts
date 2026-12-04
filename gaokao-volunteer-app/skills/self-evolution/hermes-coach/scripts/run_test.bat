@echo off
chcp 65001 >nul
echo ====================================
echo   Hermes Coach 测试脚本
echo ====================================
echo.

cd /d "%~dp0"

python test_coach.py

echo.
echo 按任意键退出...
pause >nul

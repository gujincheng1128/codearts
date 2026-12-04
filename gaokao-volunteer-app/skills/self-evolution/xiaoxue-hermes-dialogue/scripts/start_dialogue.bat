@echo off
chcp 65001 >nul
title 小雪与Hermes对话系统

:menu
cls
echo ============================================
echo   小雪与Hermes对话系统 v1.0
echo ============================================
echo.
echo  [1] 立即执行一次对话
echo  [2] 查看状态面板
echo  [3] 指定话题执行
echo  [0] 退出
echo.
echo ============================================
echo.

set /p choice="请选择: "

if "%choice%"=="1" goto run_now
if "%choice%"=="2" goto show_status
if "%choice%"=="3" goto select_topic
if "%choice%"=="0" goto end
goto menu

:run_now
echo.
echo 正在启动对话...
python "%~dp0orchestrator.py" --now
pause
goto menu

:show_status
echo.
python "%~dp0orchestrator.py" --status
pause
goto menu

:select_topic
echo.
echo 可用话题:
echo   1. skill_exchange      - 技能交换
echo   2. methodology_collision - 方法论碰撞
echo   3. innovation_lab      - 创新实验室
echo   4. challenge_duel      - 挑战对决
echo   5. blind_spot_scan     - 盲区互扫
echo   6. knowledge_verification - 知识验证
echo.
set /p topic="请输入话题编号(1-6): "

if "%topic%"=="1" set topic_name=skill_exchange
if "%topic%"=="2" set topic_name=methodology_collision
if "%topic%"=="3" set topic_name=innovation_lab
if "%topic%"=="4" set topic_name=challenge_duel
if "%topic%"=="5" set topic_name=blind_spot_scan
if "%topic%"=="6" set topic_name=knowledge_verification

echo.
echo 正在执行话题: %topic_name%
python "%~dp0orchestrator.py" --now --topic %topic_name%
pause
goto menu

:end
echo.
echo 再见！
timeout /t 2 >nul
exit

@echo off
REM 动态层激活执行脚本
REM 根据任务类型、复杂度、优先级动态激活相关层

echo Dynamic Layer Activation Script
echo ==============================

REM 设置参数
set TASK_TYPE=%1
set COMPLEXITY_SCORE=%2
set PRIORITY=%3

if "%TASK_TYPE%"=="" (
    echo Usage: activate_layers.bat [task_type] [complexity_score] [priority]
    echo Example: activate_layers.bat complex 75 medium
    exit /b 1
)

if "%COMPLEXITY_SCORE%"=="" set COMPLEXITY_SCORE=50
if "%PRIORITY%"=="" set PRIORITY=medium

echo Task Type: %TASK_TYPE%
echo Complexity Score: %COMPLEXITY_SCORE%
echo Priority: %PRIORITY%
echo.

REM 根据任务类型激活层
if "%TASK_TYPE%"=="simple" (
    echo Activating layers for simple task...
    echo Activated Layers: L1, L2
    echo Execution Order: L1, L2
)

if "%TASK_TYPE%"=="complex" (
    echo Activating layers for complex task...
    echo Activated Layers: L1, L2, L3, L4, L5, L6
    echo Execution Order: L1, L2, L3, L4, L5, L6
)

if "%TASK_TYPE%"=="optimization" (
    echo Activating layers for optimization task...
    echo Activated Layers: L4, L5, L6, L8
    echo Execution Order: L4, L5, L6, L8
)

if "%TASK_TYPE%"=="error_recovery" (
    echo Activating layers for error recovery task...
    echo Activated Layers: L3, L4, L6
    echo Execution Order: L3, L4, L6
)

if "%TASK_TYPE%"=="closed_loop" (
    echo Activating layers for closed loop task...
    echo Activated Layers: L7, L8, L9
    echo Execution Order: L7, L8, L9
)

REM 根据复杂度调整
if %COMPLEXITY_SCORE% GTR 80 (
    echo Complexity score > 80, adding L7 layer...
    echo Activated Layers: ... L7
)

REM 根据优先级调整
if "%PRIORITY%"=="high" (
    echo High priority, adding L9 layer...
    echo Activated Layers: ... L9
)

echo.
echo Layer activation completed.
echo.

REM 记录激活日志
echo Recording activation log...
python dynamic_activation/activation_algorithm.py

echo.
echo Done.
exit /b 0
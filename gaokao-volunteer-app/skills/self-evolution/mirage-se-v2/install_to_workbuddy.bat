@echo off
chcp 65001 >nul
echo ==========================================
echo  MIRAGE-SE V2 安装到 WorkBuddy
echo ==========================================
echo.

set "SOURCE=D:\aimax\skill\mirage-se-v2"
set "TARGET=D:\aimax\claw\.workbuddy\skills\mirage-se-v2"

if not exist "D:\aimax\claw\.workbuddy\skills" (
    echo 创建技能目录...
    mkdir "D:\aimax\claw\.workbuddy\skills"
)

if exist "%TARGET%" (
    echo 备份旧版本...
    move "%TARGET%" "%TARGET%.backup.%date:~0,4%%date:~5,2%%date:~8,2%"
)

echo 创建符号链接...
mklink /D "%TARGET%" "%SOURCE%"

if %errorlevel% == 0 (
    echo.
    echo ==========================================
    echo  ✅ 安装成功!
    echo ==========================================
    echo  触发词: 自我进化、自我学习、策略图谱
    echo  路径: %TARGET%
) else (
    echo.
    echo ==========================================
    echo  ❌ 安装失败，尝试复制模式...
    echo ==========================================
    xcopy /E /I /Y "%SOURCE%" "%TARGET%"
    if %errorlevel% == 0 (
        echo ✅ 复制安装成功!
    ) else (
        echo ❌ 安装失败，请检查权限
    )
)

echo.
pause

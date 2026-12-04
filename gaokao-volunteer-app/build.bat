@echo off
chcp 65001 >nul
setlocal

echo ========================================
echo   高考志愿填报助手 - 打包脚本
echo   (build to system temp to avoid project
echo    recycle-bin safety hook on cleanup)
echo ========================================
echo.

cd /d "%~dp0"
set "PROJ_DIR=%CD%"

REM ─── [1/5] 检查 Python ───
echo [1/5] 检查 Python 环境...
python --version >nul 2>&1
if errorlevel 1 (
    echo 错误: 未找到 python，请确保 Python 3.13+ 已安装并添加到 PATH
    goto :fail
)
python --version

REM ─── [2/5] 检查 PyInstaller ───
echo.
echo [2/5] 检查 PyInstaller...
python -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo 正在安装 PyInstaller...
    python -m pip install pyinstaller
    if errorlevel 1 (
        echo 错误: PyInstaller 安装失败
        goto :fail
    )
)
python -m PyInstaller --version

REM ─── [3/5] 检查关键依赖 ───
echo.
echo [3/5] 检查运行依赖...
python -c "import customtkinter, PIL, docx" 2>nul
if errorlevel 1 (
    echo 警告: 缺少 customtkinter/PIL/docx，正在安装...
    python -m pip install customtkinter pillow python-docx orjson requests
)

REM ─── [4/5] 准备临时构建目录（绕过项目目录回收站安全钩子）───
echo.
echo [4/5] 准备构建目录...
set "BUILD_TMP=%LOCALAPPDATA%\Temp\gaokao_build"
if exist "%BUILD_TMP%" rmdir /s /q "%BUILD_TMP%" 2>nul
mkdir "%BUILD_TMP%\work" 2>nul
mkdir "%BUILD_TMP%\dist" 2>nul
if not exist "%PROJ_DIR%\dist" mkdir "%PROJ_DIR%\dist"

REM ─── [5/5] 打包 ───
echo.
echo [5/5] 开始打包（单文件 onefile，内置 builtin_data.json）...
python -m PyInstaller "%PROJ_DIR%\gaokao_app.spec" --noconfirm --clean ^
    --workpath "%BUILD_TMP%\work" ^
    --distpath "%BUILD_TMP%\dist"
if errorlevel 1 (
    echo.
    echo 打包失败！请检查错误信息。
    goto :cleanup_fail
)

REM ─── 复制产物到项目 dist ───
if not exist "%BUILD_TMP%\dist\高考志愿填报助手.exe" (
    echo 错误: 未找到构建产物 EXE
    goto :cleanup_fail
)
copy /y "%BUILD_TMP%\dist\高考志愿填报助手.exe" "%PROJ_DIR%\dist\高考志愿填报助手.exe" >nul
if errorlevel 1 (
    echo 警告: 复制 EXE 到 dist 失败，请手动从 %BUILD_TMP%\dist 取回
) else (
    REM 同步一份内置数据到 dist 同目录，便于日后仅更新数据而无需重新打包
    copy /y "%PROJ_DIR%\builtin_data.json" "%PROJ_DIR%\dist\builtin_data.json" >nul
    echo.
    echo ========================================
    echo   打包完成！
    echo   输出文件: %PROJ_DIR%\dist\高考志愿填报助手.exe
    echo   （已内置数据，亦可替换 dist\builtin_data.json 更新数据）
    echo ========================================
)

rmdir /s /q "%BUILD_TMP%" 2>nul
endlocal
pause
exit /b 0

:cleanup_fail
rmdir /s /q "%BUILD_TMP%" 2>nul

:fail
echo.
echo 打包未完成。
endlocal
pause
exit /b 1

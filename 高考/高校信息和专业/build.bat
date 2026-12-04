@echo off
chcp 65001 >nul
echo 正在安装依赖...
pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo 依赖安装失败，请检查网络
    pause
    exit /b 1
)
echo 正在打包...
pyinstaller -F -w -n "高考院校专业查询工具" main.py
if %errorlevel% equ 0 (
    echo 打包完成！exe文件在 dist\高考院校专业查询工具.exe
) else (
    echo 打包失败，请查看错误信息
)
pause

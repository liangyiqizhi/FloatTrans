@echo off
cd /d "%~dp0"
title 浮译 · 依赖修复

echo [1/2] 检查运行依赖...
python -c "import PySide6, PIL" 2>nul
if errorlevel 1 (
    echo        缺少依赖，开始安装（首次约 1-3 分钟，请勿关闭窗口）...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo        安装失败，常见原因是网络不通。
        echo        可手动执行：python -m pip install -r requirements.txt
        echo.
        pause
        exit /b 1
    )
) else (
    echo        依赖正常。
)

echo [2/2] 启动浮译...
start "" pythonw "main.py"
exit /b 0

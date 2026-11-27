@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动浮译（调试模式，会显示日志）...
echo 关闭此窗口即退出程序。
echo.
python main.py
pause

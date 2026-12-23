@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo === 武功山徒步助手 启动中 ===
echo 浏览器会自动打开 http://127.0.0.1:8001
echo 关闭：关掉这个黑窗口即可
echo.
python hike.py
pause

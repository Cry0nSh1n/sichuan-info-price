@echo off
chcp 65001 >nul
title 四川省信息价汇总系统 V2

cd /d "%~dp0"

echo ============================================================
echo   四川省建设工程信息价汇总系统 V2
echo   专业级工程价格信息查询 · 分析 · 导出
echo ============================================================
echo.

REM 检查 Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到 Python，请先安装 Python 3.10+
    echo 下载地址: https://www.python.org/downloads/
    pause
    exit /b 1
)

REM 检查依赖
python -c "import flask, requests, openpyxl" 2>nul
if errorlevel 1 (
    echo [首次运行] 正在安装依赖...
    pip install flask requests openpyxl xlrd python-dotenv pdfplumber pystray Pillow
    echo.
)

REM 检查 .env
if not exist ".env" (
    echo ────────────────────────────────────────
    echo   首次运行，请配置领材网账号
    echo   （用于自动采集信息价数据）
    echo ────────────────────────────────────────
    echo.
    set /p phone="请输入领材网手机号: "
    set /p password="请输入领材网密码: "
    (echo LINGCAI_USERNAME=%phone%
     echo LINGCAI_PASSWORD=%password%
     echo SHARING_ENABLED=false) > .env
    echo.
    echo ✓ 配置已保存到 .env
    echo.
)

REM 运行数据库迁移
python migrate_v2.py 2>nul

REM 启动 GUI 桌面应用
echo 正在启动...
pythonw gui_app.py
if errorlevel 1 (
    echo GUI启动失败，尝试命令行模式...
    python web_app.py
)

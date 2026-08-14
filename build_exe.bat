@echo off
chcp 65001 >nul
title 四川信息价汇总系统 - 打包工具

echo ============================================================
echo   四川省信息价汇总系统 - 一键打包为 EXE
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

echo [1/3] 安装依赖...
pip install pyinstaller pystray Pillow flask requests openpyxl xlrd python-dotenv 2>nul
echo      依赖安装完成
echo.

echo [2/3] 开始打包（需要1-3分钟，请耐心等待）...
pyinstaller "四川信息价汇总系统.spec" --clean --noconfirm
echo.

if errorlevel 1 (
    echo [错误] 打包失败，请检查错误信息
    pause
    exit /b 1
)

echo [3/3] 打包完成！
echo.
echo ============================================================
echo   输出文件: dist\四川信息价汇总系统.exe
echo.
echo   使用方法:
echo     1. 将 dist 文件夹中的 exe 复制到任意目录
echo     2. 首次运行会自动创建 .env 配置文件
echo     3. 双击 exe 即可启动，自动包含所有功能
echo.
echo   功能清单:
echo     - GUI数据面板（21市州状态一览）
echo     - Web查询界面（自动启动，端口5000）
echo     - 定时自动采集（每月1日08:30）
echo     - 系统托盘常驻（后台运行不占窗口）
echo     - 一键导出Excel
echo ============================================================
echo.

pause

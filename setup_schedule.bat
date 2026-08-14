@echo off
chcp 65001 >nul
echo.
echo ============================================================
echo   创建Windows计划任务 - 每月自动采集信息价
echo ============================================================
echo.
echo 将在Windows任务计划程序中创建定时任务:
echo   - 任务名称: 四川信息价月度采集
echo   - 执行时间: 每月1日 08:30
echo   - 执行内容: python main.py --collect-now
echo.
set /p CONFIRM="确认创建？(Y/N): "
if /i not "%CONFIRM%"=="Y" (
    echo 已取消。
    pause
    exit /b 0
)

cd /d "%~dp0"

:: 获取Python完整路径
for /f "tokens=*" %%i in ('where python') do set PYTHON_PATH=%%i

:: 创建计划任务
schtasks /create ^
    /tn "四川信息价月度采集" ^
    /tr "\"%PYTHON_PATH%\" \"%~dp0main.py\" --collect-now" ^
    /sc monthly ^
    /d 1 ^
    /st 08:30 ^
    /f

if errorlevel 1 (
    echo.
    echo [错误] 创建失败。请以管理员身份运行此脚本。
    echo 右键点击此文件 -^> 以管理员身份运行
) else (
    echo.
    echo [成功] 计划任务已创建！
    echo 可在 "任务计划程序" 中查看和管理。
    echo.
    echo 如需删除: schtasks /delete /tn "四川信息价月度采集" /f
)

echo.
pause

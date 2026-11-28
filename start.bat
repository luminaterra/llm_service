@echo off
title LLM 服务启动脚本
echo.
echo ==========================================
echo   LLM 内部服务启动器
echo ==========================================
echo.

:: 检查 Python 环境
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ❌ 未检测到 Python！请先安装 Python 3.11+
    pause
    exit /b 1
)

:: 进入项目目录
cd /d "%~dp0"

:: 激活虚拟环境（如果存在）
if exist venv\Scripts\activate.bat (
    call venv\Scripts\activate.bat
    echo ✓ 虚拟环境已激活
) else (
    echo ⚠ 未检测到虚拟环境，将使用全局 Python
)

:: 安装依赖
echo.
echo 📦 安装依赖包...
pip install -r requirements.txt >nul 2>&1
if %errorlevel% neq 0 (
    echo ❌ 依赖安装失败！
    pause
    exit /b 1
)
echo ✓ 依赖安装完成

:: 显示配置信息
echo.
echo ==========================================
echo   服务配置信息
echo ==========================================
echo.
echo   后端 Ollama: %OLLAMA_BASE%
echo   API 端口: %SERVER_PORT%
echo   默认模型: %DEFAULT_MODEL%
echo.
echo ==========================================

:main_menu
echo.
echo ==========================================
echo   请选择启动模式
echo ==========================================
echo.
echo   1) 启动 LLM API 服务 (标准模式)
echo   2) 启动 LLM API 服务 + 监控面板 (推荐)
echo   3) 仅启动监控面板 (轻量级)
echo   4) 退出
echo.
set /p choice="请输入选项 (1-4): "

if %choice%==1 goto start_service
if %choice%==2 goto start_with_monitor
if %choice%==3 goto start_monitor_only
if %choice%==4 exit

echo 无效选项，请重试。
timeout /t 2 >nul
goto main_menu

:start_service
echo.
echo 🚀 启动 LLM API 服务...
echo 访问地址: http://localhost:%SERVER_PORT%
echo 用户可访问: http://[服务器局域网IP]:%SERVER_PORT%
echo.
echo 按 Ctrl+C 停止服务
echo.

python -c "
import os
os.environ['OLLAMA_BASE'] = 'http://localhost:11434'
os.environ['DEFAULT_MODEL'] = 'qwen3.8:27b'
from app import app
import uvicorn
uvicorn.run(app, host='0.0.0.0', port=8080, reload=False)
" || python app.py
exit /b

:start_with_monitor
echo.
echo 🚀 启动 LLM API 服务 + 监控面板...
echo 服务访问: http://localhost:8080
echo 监控面板: http://localhost:8090
echo.
echo 按 Ctrl+C 停止所有服务
echo.

:: 启动 API 服务
start "" python -c "
import os
os.environ['OLLAMA_BASE'] = 'http://localhost:11434'
os.environ['DEFAULT_MODEL'] = 'qwen3.8:27b'
from app import app
import uvicorn
uvicorn.run(app, host='0.0.0.0', port=8080, reload=False)
" >NUL 2>&1 &

:: 等待 API 服务就绪
timeout /t 3 >nul

:: 启动监控面板
python monitor.py
exit /b

:start_monitor_only
echo.
echo 📊 仅启动监控面板...
echo 监控面板地址: http://localhost:8090
echo.
python monitor.py
exit /b

:exit
echo.
echo 已退出启动脚本。
pause

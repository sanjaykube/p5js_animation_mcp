@echo off
echo.
echo ========================================
echo   P5.js MCP Server + Local Inspector
echo ========================================
echo.

REM Check if node is installed
where node >nul 2>nul
if %errorlevel% neq 0 (
    echo ERROR: Node.js nahi mila!
    echo Install karo: https://nodejs.org
    pause
    exit /b 1
)

REM Activate venv
call venv\Scripts\activate.bat

REM Start MCP server in background
echo [1/2] MCP Server start ho raha hai...
start "P5MCP-Server" /min cmd /c "python mcp_server.py --inspector"

REM Wait for server to start
timeout /t 3 /nobreak >nul

REM Start local inspector
echo [2/2] Inspector start ho raha hai...
echo.
echo Inspector browser mein khulega...
echo MCP URL: http://127.0.0.1:8000/mcp
echo.
npx @modelcontextprotocol/inspector@0.14.0 http://127.0.0.1:8000/mcp

pause

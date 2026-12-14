@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

if exist "dist\WallpaperStudio.exe" (
    start "" "dist\WallpaperStudio.exe"
    exit /b
)

where pyw.exe >nul 2>nul
if not errorlevel 1 (
    start "" pyw.exe -3 "%~dp0main.pyw"
    exit /b
)

where pythonw.exe >nul 2>nul
if not errorlevel 1 (
    start "" pythonw.exe "%~dp0main.pyw"
    exit /b
)

if exist "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe" (
    start "" "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe" "%~dp0main.pyw"
    exit /b
)

echo 未找到 Python。请先安装 Python 3，并执行 python -m pip install -r requirements.txt。
echo 也可以直接使用 dist\WallpaperStudio.exe（如果已经打包）。
pause

@echo off
setlocal
echo ============================================
echo  Lesson Studio v2 - Windows 11 EXE Builder
echo ============================================

set PY_CMD=python
python --version >nul 2>&1
if errorlevel 1 (
    py -3 --version >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] Python 3.11+ was not found in PATH.
        echo Please install Python from https://www.python.org/downloads/
        pause
        exit /b 1
    )
    set PY_CMD=py -3
)

if not exist ".venv" (
    echo [1/4] Creating virtual environment...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create .venv
        pause
        exit /b 1
    )
)

call .venv\Scripts\activate.bat

echo [2/4] Installing dependencies...
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies.
    pause
    exit /b 1
)

echo [3/4] Building LessonStudioV2.exe with PyInstaller...
pyinstaller --noconfirm --clean lesson_studio.spec
if errorlevel 1 (
    echo [ERROR] PyInstaller build failed.
    pause
    exit /b 1
)

echo [4/4] Done! Output: dist\LessonStudioV2.exe
pause

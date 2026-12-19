@echo off
REM Build script for Windows
chcp 65001 >nul

echo Building Ænglisc Toolkit for Windows...

REM Check if virtual environment is activated
if "%VIRTUAL_ENV%"=="" (
    echo Activating virtual environment...
    call .venv\Scripts\activate.bat
)

REM Install PyInstaller if not already installed
python -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo Installing PyInstaller...
    pip install pyinstaller
)

REM Clean previous builds
echo Cleaning previous builds...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

REM QtHelp assets (.qch/.qhc) are built on the maintainer's Mac with `make help-assets`
REM and committed (see `make release-check`), so Windows ships the same bytes.

REM Verify bundled PDF engine assets
echo Verifying bundled Tectonic assets...
python scripts\verify_tectonic_assets.py
if errorlevel 1 exit /b 1

REM Build the application
echo Building application...
pyinstaller aenglisc_toolkit.spec
if errorlevel 1 exit /b 1

REM Check if build succeeded
if exist "dist\Ænglisc Toolkit\Ænglisc Toolkit.exe" (
    echo Application built successfully!
    echo Location: dist\Ænglisc Toolkit\Ænglisc Toolkit.exe
) else (
    echo Build failed - Ænglisc Toolkit.exe not found
    exit /b 1
)

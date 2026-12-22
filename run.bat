@echo off
cd /d %~dp0
title Exalt Eye

where python >nul 2>&1
if errorlevel 1 goto nopython

python -c "import keyboard, PIL, numpy, pytesseract, winrt.windows.media.ocr, winrt.windows.graphics.imaging, winrt.windows.storage.streams, winrt.windows.globalization" >nul 2>&1
if errorlevel 1 goto install

python overlay.py
pause
exit /b

:nopython
echo.
echo Python was not found on this PC.
echo Exalt Eye needs Python to run. Install it free from python.org
echo On the FIRST screen of the Python installer, tick the box
echo "Add python.exe to PATH" at the bottom, then click Install Now.
echo After installing Python, double-click run.bat again.
echo.
pause
exit /b

:install
echo.
echo First launch: installing what's needed, this can take a minute...
echo This only happens once.
echo.
python -m pip install -r requirements.txt
if errorlevel 1 goto pipfail
python -c "import keyboard, PIL, numpy, pytesseract, winrt.windows.media.ocr, winrt.windows.graphics.imaging, winrt.windows.storage.streams, winrt.windows.globalization" >nul 2>&1
if errorlevel 1 goto pipfail
echo.
echo Done installing. Starting Exalt Eye...
echo.
python overlay.py
pause
exit /b

:pipfail
echo.
echo Something went wrong while installing the pieces Exalt Eye needs.
echo Check your internet connection, then double-click run.bat to try again.
echo If it keeps failing, send a screenshot of this window to exalteye@muse.ai
echo.
pause
exit /b

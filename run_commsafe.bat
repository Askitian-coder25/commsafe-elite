@echo off
title CommSafe Home Server
echo ======================================================
echo           CommSafe Community Safety Network
echo ======================================================
echo.
echo Cleaning up existing sessions...
taskkill /f /im python.exe /fi "windowtitle eq CommSafe Server Console*" 2>nul
netstat -ano | findstr :5000 > nul && (
    echo Port 5000 is busy. Attempting to free it...
    for /f "tokens=5" %%a in ('netstat -aon ^| findstr :5000') do taskkill /f /pid %%a 2>nul
)

echo Checking dependencies...
python -m pip install -r requirements.txt --quiet

echo Starting CommSafe Elite Server...
start "CommSafe Server Console" python app.py

echo Waiting for initialization...
timeout /t 5 /nobreak > nul

echo Opening CommSafe Dashboard...
start msedge --app=http://127.0.0.1:5000
echo.
echo DONE! Look at the 'CommSafe Server Console' window 
echo to find the Network Address for other devices.
echo.
pause

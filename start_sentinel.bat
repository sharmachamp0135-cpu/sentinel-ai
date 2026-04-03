@echo off
title Sentinel AI Launcher
echo =========================================
echo 🛡️ Starting Sentinel AI Architecture...
echo =========================================

echo.
echo [*] Waking up the Engine (FastAPI)...
start "Sentinel Backend Engine" cmd /k "uvicorn main:app --reload"

echo [*] Giving the Brain 3 seconds to load...
timeout /t 3 /nobreak >nul

echo [*] Starting the Pulse (Simulator)...
start "Sentinel Traffic Simulator" cmd /k "python simulator.py"

echo [*] Launching the Eyes (SOC Dashboard)...
start "Sentinel SOC Dashboard" cmd /k "streamlit run app.py"

echo.
echo 🚀 All systems are GO! You can close this launcher window.
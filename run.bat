@echo off
title Botnil Fb Dl Launcher
echo ---------------------------------------
echo      Starting Botnil Fb Dl...
echo ---------------------------------------
python main.py
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Application failed to start.
    echo Please ensure Python and all requirements are installed:
    echo pip install yt-dlp customtkinter Pillow undetected-chromedriver
    echo.
    pause
)

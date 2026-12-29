@echo off
cd /d "%~dp0.."
echo Generando icono...
.\.venv\Scripts\python.exe scripts\make_icon.py
echo Compilando UnirPDF con Nuitka (nativo C)...
.\.venv\Scripts\python.exe scripts\build_nuitka.py
echo.
if exist "releases\UnirPDF-1.0.0-windows-amd64.zip" (
  echo Listo: releases\UnirPDF-1.0.0-windows-amd64.zip
) else (
  echo Error: no se genero el paquete.
)
pause

@echo off
REM COVENANT_CHAT.bat -- one double-click to talk to the covenant.
REM
REM Every turn is answered on your own machines: TETSU first, then the small
REM model on this one. From 2026-09-07 to 2026-12-24 every turn went to a job in
REM the PUBLIC repository; it never does now (A592). If neither machine answers,
REM the chat says so and why. See the header of covenant_chat.py.
REM
REM !help inside for commands; !quit or close the window to end.
title COVENANT -- chat
cd /d "%~dp0"
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
"%PY%" covenant_chat.py
echo.
pause
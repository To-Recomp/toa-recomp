@echo off
rem Starts the game built by toa-prepare (Windows).
py -3 "%~dp0toa-start" %*
exit /b %errorlevel%

@echo off
rem Entry point of the launcher's prepare step (Windows): Python 3.11 or later through the py launcher.
py -3 "%~dp0toa-prepare" %*
exit /b %errorlevel%

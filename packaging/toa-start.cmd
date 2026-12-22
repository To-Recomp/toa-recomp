@echo off
rem Starts the game built by toa-prepare (Windows): Python through the py launcher when there is one, else python.
where py >nul 2>nul && goto :launcher
python "%~dp0toa-start" %*
exit /b %errorlevel%
:launcher
py -3 "%~dp0toa-start" %*
exit /b %errorlevel%

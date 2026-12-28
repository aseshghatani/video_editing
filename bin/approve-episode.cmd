@echo off
pushd "%~dp0.."
python -m src.cli approve-episode %*
set RC=%ERRORLEVEL%
popd
exit /b %RC%

@echo off
pushd "%~dp0.."
python -m src.cli new-episode %*
set RC=%ERRORLEVEL%
popd
exit /b %RC%

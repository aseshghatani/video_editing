@echo off
pushd "%~dp0.."
python -m src.cli new-series %*
set RC=%ERRORLEVEL%
popd
exit /b %RC%

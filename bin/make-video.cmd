@echo off
pushd "%~dp0.."
python -m src.cli make-video %*
set RC=%ERRORLEVEL%
popd
exit /b %RC%

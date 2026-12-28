@echo off
pushd "%~dp0.."
python -m src.cli approve-storyboard %*
set RC=%ERRORLEVEL%
popd
exit /b %RC%

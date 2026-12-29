@echo off
rem Measures the agent. Usage: scripts\evaluate.cmd dev   or   scripts\evaluate.cmd test
rem Stop it at any time with Ctrl+C. The next start goes on where it stopped.
setlocal
cd /d "%~dp0\.."
set SPLIT=%1
if "%SPLIT%"=="" set SPLIT=dev
set RUN=.venv\Scripts\overbilled

%RUN% check || exit /b 1

set OVERBILLED_CONTRACT_ACCESS=search
%RUN% eval --split %SPLIT% --out results\%SPLIT%-search.md || exit /b 1
%RUN% eval --split %SPLIT% --attack --out results\%SPLIT%-search-attack.md || exit /b 1

set OVERBILLED_CONTRACT_ACCESS=full
%RUN% eval --split %SPLIT% --out results\%SPLIT%-full.md || exit /b 1

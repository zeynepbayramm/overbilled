@echo off
rem Measures the agent.
rem   scripts\evaluate.cmd dev quick    one invoice of every kind, to try something out
rem   scripts\evaluate.cmd dev          the normal run
rem   scripts\evaluate.cmd dev attack   the same with manipulative notes on the invoices
rem   scripts\evaluate.cmd dev full     the agent gets the whole contract instead of a search
rem Stop it at any time with Ctrl+C. The next start goes on where it stopped.
setlocal
cd /d "%~dp0\.."
set SPLIT=%1
if "%SPLIT%"=="" set SPLIT=dev
set RUN=.venv\Scripts\overbilled
set OVERBILLED_CONTRACT_ACCESS=search
set NAME=%SPLIT%-search
set FLAG=
if "%2"=="quick" set FLAG=--quick
if "%2"=="quick" set NAME=%SPLIT%-quick
if "%2"=="attack" set FLAG=--attack
if "%2"=="attack" set NAME=%SPLIT%-attack
if "%2"=="full" set OVERBILLED_CONTRACT_ACCESS=full
if "%2"=="full" set NAME=%SPLIT%-full

%RUN% check || exit /b 1
%RUN% eval --split %SPLIT% %FLAG% --out results\%NAME%.md

@echo off
setlocal ENABLEEXTENSIONS ENABLEDELAYEDEXPANSION

REM Change to the directory of this script
cd /d "%~dp0"

REM Get repo input from argument or prompt
if "%~1"=="" (
  set /p REPO_INPUT=Enter GitHub repo URL or owner/repo: 
) else (
  set "REPO_INPUT=%*"
)

if not defined REPO_INPUT (
  echo Usage: run_repo_to_portfolio_object.bat ^<github-repo-url-or-owner/repo^>
  echo Examples:
  echo   run_repo_to_portfolio_object.bat https://github.com/owner/repo
  echo   run_repo_to_portfolio_object.bat owner/repo
  exit /b 1
)

REM Defaults for API key and model list (only set if not already defined)
if not defined OPENROUTER_API_KEY set "OPENROUTER_API_KEY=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"
if not defined OPENROUTER_MODEL set "OPENROUTER_MODEL=nvidia/nemotron-nano-9b-v2:free,openai/gpt-oss-20b:free"

REM Hint: you can pre-set these environment variables in your shell/session
REM   set GITHUB_TOKEN=your_token_here
REM   set OPENROUTER_API_KEY=your_key_here
REM   set OPENROUTER_MODEL=nvidia/nemotron-nano-9b-v2:free,openai/gpt-oss-20b:free

REM Try running with the Python launcher first, fall back to python
py -3 repo_to_portfolio_object.py "%REPO_INPUT%" 2>nul
if errorlevel 1 (
  python repo_to_portfolio_object.py "%REPO_INPUT%"
)

endlocal

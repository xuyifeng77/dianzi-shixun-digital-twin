@echo off
chcp 936 >nul
setlocal
cd /d "%~dp0"

set "PYEXE="
set "PYARG="

rem 1) 优先用 PATH 里的 python（排除微软商店的占位程序）
python --version >nul 2>nul
if not errorlevel 1 (
  for /f "delims=" %%p in ('where python') do if not defined PYEXE set "PYEXE=%%p"
)

rem 2) 其次 py 启动器
if not defined PYEXE (
  py -3 --version >nul 2>nul
  if not errorlevel 1 (
    for /f "delims=" %%p in ('where py') do if not defined PYEXE set "PYEXE=%%p"
    set "PYARG=-3"
  )
)

rem 3) 最后退到 DSH 自带 Python（本机没装 Python 时也能跑）
if not defined PYEXE (
  if exist "%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe" (
    set "PYEXE=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
  )
)

if not defined PYEXE (
  echo [错误] 没有找到可用的 Python。
  echo 请安装 Python 3.8+ 并勾选 Add Python to PATH 后重试。
  pause
  exit /b 1
)

rem 不带参数时默认假数据；接真板子把 --camera ... 写在后面
set "ARGS=%*"
if "%ARGS%"=="" set "ARGS=--mock"

echo ============================================================
echo   看板启动中：http://127.0.0.1:8000/
echo   参数：%ARGS%
echo   停止：关掉标题为 dash-server 的窗口，或按 Ctrl+C
echo ============================================================

start "dash-server" cmd /k call "%PYEXE%" %PYARG% -u app.py --port 8000 %ARGS%

if not "%DASH_NO_BROWSER%"=="1" (
  timeout /t 2 >nul
  start "" http://127.0.0.1:8000/
)
endlocal

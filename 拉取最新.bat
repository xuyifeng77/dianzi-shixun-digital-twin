@echo off
chcp 936 >nul
setlocal EnableExtensions
cd /d "%~dp0"

rem ============================================================
rem  拉取最新.bat  —  每次开工前双击运行
rem  作用：把 GitHub origin/main 的最新文件拉到本地；
rem        本地未提交的改动会先自动暂存（autostash），拉完再恢复。
rem  参数：无。自动化调用时可设 DSH_NO_PAUSE=1 跳过结尾暂停。
rem ============================================================

echo ============================================================
echo   拉取最新文件  origin/main
echo   目录: %CD%
echo ============================================================
echo.

set "GIT=git"
where git >nul 2>nul
if not errorlevel 1 goto :have_git
if not exist "%ProgramFiles%\Git\cmd\git.exe" goto :no_git
set "GIT=%ProgramFiles%\Git\cmd\git.exe"
:have_git
"%GIT%" --version >nul 2>nul
if errorlevel 1 goto :no_git

"%GIT%" rev-parse --is-inside-work-tree >nul 2>nul
if errorlevel 1 goto :no_repo

echo [1/2] 当前本地状态：
"%GIT%" status --short
echo.

echo [2/2] 拉取并变基（本地未提交改动自动暂存）
"%GIT%" pull --rebase --autostash origin main
if errorlevel 1 goto :pull_failed

echo.
echo [完成] 已同步到最新。最近三次提交：
"%GIT%" log --oneline -3
goto :end

:pull_failed
echo.
echo [失败] 拉取或变基没有完成，多半是文件冲突。
echo        处理办法：
echo          1) git status            查看冲突文件
echo          2) 手工改好后  git add -A
echo          3) git rebase --continue
echo        不想继续这次变基：git rebase --abort
goto :end

:no_git
echo [错误] 找不到 git，请先安装 Git for Windows。
goto :end

:no_repo
echo [错误] 当前目录不是 git 仓库，请把本脚本放在仓库根目录。

:end
if not "%DSH_NO_PAUSE%"=="1" pause

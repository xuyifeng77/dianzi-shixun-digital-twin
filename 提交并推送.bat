@echo off
chcp 936 >nul
setlocal EnableExtensions
cd /d "%~dp0"

rem ============================================================
rem  提交并推送.bat  —  每次收工前双击运行
rem  作用：暂存全部改动 -> 提交 -> 先拉取变基 -> 推送到 origin/main
rem  用法：双击直接运行（自动提交说明带时间）；
rem        或命令行传说明：提交并推送.bat "docs(D): 看板 v3.1"
rem  自动化调用时可设 DSH_NO_PAUSE=1 跳过结尾暂停。
rem ============================================================

set "MSG=%~1"
if "%MSG%"=="" set "MSG=chore: 同步 %DATE% %TIME%"

echo ============================================================
echo   提交并推送  origin/main
echo   目录: %CD%
echo   说明: %MSG%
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

echo [1/4] 暂存全部改动（含新文件、删除）...
"%GIT%" add -A

"%GIT%" diff --cached --quiet
if not errorlevel 1 goto :no_commit

echo [2/4] 提交：%MSG%
"%GIT%" commit -m "%MSG%"
if errorlevel 1 goto :commit_failed
goto :after_commit

:no_commit
echo [2/4] 没有新的改动需要提交。

:after_commit
echo.
echo [3/4] 先拉取最新并变基（有本地改动会自动暂存）...
"%GIT%" pull --rebase --autostash origin main
if errorlevel 1 goto :pull_failed

echo.
echo [4/4] 推送到 origin/main ...
"%GIT%" push origin main
if errorlevel 1 goto :push_failed

echo.
echo [完成] 已推送。最近三次提交：
"%GIT%" log --oneline -3
goto :end

:pull_failed
echo.
echo [失败] 拉取/变基有冲突，先不要推送。
echo        解决冲突后：git add -A  ^&^&  git rebase --continue
echo        放弃本次变基：git rebase --abort
goto :end

:commit_failed
echo [失败] 提交失败，请检查 git 配置。
goto :end

:push_failed
echo.
echo [失败] 推送未成功：确认已登录 GitHub（凭据管理器）且对仓库有写权限。
goto :end

:no_git
echo [错误] 找不到 git，请先安装 Git for Windows。
goto :end

:no_repo
echo [错误] 当前目录不是 git 仓库，请把本脚本放在仓库根目录。

:end
if not "%DSH_NO_PAUSE%"=="1" pause

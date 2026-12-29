@echo off
setlocal EnableExtensions
set "PYTHONNOUSERSITE="
title 一键安装 pywinauto 0.6.9 及依赖（兼容新旧版 Python）

rem ==================== 可修改的配置 ====================
rem 1) 默认留空 = 自动查找本机所有 Python 并逐个全部安装；
rem    如果只想装某一个，就填对应 python.exe 的完整路径
rem    （支持 Python 2.7 / 3.x，老版本 3.4~3.6 也能用）
set "PY="

rem 2) pywinauto 0.6.9 源码包位置（tar.gz 或解压后的文件夹都可以）；
rem    留空或找不到时，会自动在 脚本所在目录（含子目录） / 当前目录 / 各磁盘根目录 查找，
rem    还是找不到就从网上下载同版本 0.6.9
set "PKG="

rem 3) requests 离线 whl 包目录（留空会自动在 脚本所在目录 / 当前目录 查找）
rem    优先用 python-all requests2.25.1（纯 Python 包，Python 2.7 ~ 3.12 均可）
rem    找不到时才退回 python3.7.4 requests2.22.0（只适合 Python 3.7 及以下）
set "WHL="
rem ====================================================

rem 镜像源（按顺序尝试：华为云 -> 清华 -> pip 默认源）
set "M1=https://mirrors.huaweicloud.com/repository/pypi/simple/"
set "H1=mirrors.huaweicloud.com"
set "M2=https://pypi.tuna.tsinghua.edu.cn/simple"
set "H2=pypi.tuna.tsinghua.edu.cn"

echo ==================================================
echo  一键安装: six / comtypes / pywin32 / requests / pywinauto 0.6.9
echo  另含本地 requests 离线包（断网也能装 requests）
echo ==================================================
echo.

rem ---------- 1. 收集本机所有 Python ----------
set "LIST=%TEMP%\pywinauto_targets_%RANDOM%.txt"
type nul > "%LIST%"

if defined PY (
  echo 已指定 PY，只安装到: %PY%
  call :add_target "%PY%"
) else (
  echo 未指定 PY，自动收集本机所有 Python 并逐个安装 ...
  rem A. py 启动器登记的所有 Python（每个版本号单独查路径）
  for /f "tokens=1" %%v in ('py -0 2^>nul') do call :add_by_tag "%%v"
  rem B. PATH 里的所有 python
  for /f "delims=" %%i in ('where python 2^>nul') do call :add_target "%%i"
  rem C. 常见安装目录（老版本 Python 可能没装 py 启动器、也不在 PATH 里）
  for %%d in ("C:\Python27" "C:\Python34" "C:\Python35" "C:\Python36" "C:\Python37" "C:\Python38" "C:\Python39" "C:\Python310" "C:\Python311" "C:\Python312" "C:\Python313" "C:\Python314" "C:\Program Files\Python*" "C:\Program Files (x86)\Python*" "%LOCALAPPDATA%\Programs\Python\Python*" "C:\ProgramData\miniconda3" "C:\ProgramData\miniconda3\envs\*" "C:\ProgramData\Anaconda3" "C:\ProgramData\Anaconda3\envs\*" "%USERPROFILE%\miniconda3" "%USERPROFILE%\miniconda3\envs\*" "%USERPROFILE%\Anaconda3" "%USERPROFILE%\Anaconda3\envs\*" "%USERPROFILE%\.conda\envs\*" "%LOCALAPPDATA%\miniconda3\envs\*" "%LOCALAPPDATA%\anaconda3\envs\*") do (
    if exist "%%~d\python.exe" call :add_target "%%~d\python.exe"
  )
)

set /a TOTAL=0
for /f "usebackq delims=" %%p in ("%LIST%") do set /a TOTAL+=1
if "%TOTAL%"=="0" (
  echo [错误] 没找到任何可用的 Python，请把本文件开头的 PY 改成 python.exe 的完整路径。
  goto :fail
)
echo.
echo 共找到 %TOTAL% 个 Python，将逐个安装：
for /f "usebackq delims=" %%p in ("%LIST%") do echo   - %%p
echo.

rem ---------- 2. 找 pywinauto 源码包 ----------
if defined PKG if not exist "%PKG%" set "PKG="
if not defined PKG if exist "%~dp0pywinauto-0.6.9.tar.gz" set "PKG=%~dp0pywinauto-0.6.9.tar.gz"
if not defined PKG if exist "%~dp0pywinauto-0.6.9\pywinauto-0.6.9\setup.py" set "PKG=%~dp0pywinauto-0.6.9\pywinauto-0.6.9"
if not defined PKG if exist "%CD%\pywinauto-0.6.9.tar.gz" set "PKG=%CD%\pywinauto-0.6.9.tar.gz"
if not defined PKG if exist "%CD%\pywinauto-0.6.9\pywinauto-0.6.9\setup.py" set "PKG=%CD%\pywinauto-0.6.9\pywinauto-0.6.9"
rem 在脚本所在目录（含子目录）里递归查找，解压层级不同也能找到
if not defined PKG (
  for /f "delims=" %%f in ('dir /b /s /a-d "%~dp0pywinauto-0.6.9.tar.gz" 2^>nul') do (
    if not defined PKG set "PKG=%%f"
  )
)
if not defined PKG (
  for /f "delims=" %%f in ('dir /b /s /a-d "%~dp0pywinauto-0.6.9\setup.py" 2^>nul') do (
    if not defined PKG for %%x in ("%%~dpf.") do set "PKG=%%~fx"
  )
)
if not defined PKG (
  for %%d in (C D E F G H I J K L M N O P Q R S T U V W X Y Z) do (
    if not defined PKG if exist "%%d:\pywinauto-0.6.9.tar.gz" set "PKG=%%d:\pywinauto-0.6.9.tar.gz"
  )
)
if not defined PKG (
  for %%d in (C D E F G H I J K L M N O P Q R S T U V W X Y Z) do (
    if not defined PKG if exist "%%d:\pywinauto-0.6.9\pywinauto-0.6.9\setup.py" set "PKG=%%d:\pywinauto-0.6.9\pywinauto-0.6.9"
  )
)
if defined PKG (
  echo 使用本地源码包: %PKG%
) else (
  echo 本机没找到 pywinauto 0.6.9 源码包，稍后从网上下载同版本安装。
)
echo.

rem ---------- 2.5. 找 requests 离线包目录 ----------
if defined WHL if not exist "%WHL%" set "WHL="
if not defined WHL if exist "%~dp0python-all requests2.25.1\requests-2.25.1-py2.py3-none-any.whl" set "WHL=%~dp0python-all requests2.25.1"
if not defined WHL if exist "%CD%\python-all requests2.25.1\requests-2.25.1-py2.py3-none-any.whl" set "WHL=%CD%\python-all requests2.25.1"
if not defined WHL if exist "%~dp0python3.7.4 requests2.22.0\requests-2.22.0-py2.py3-none-any.whl" set "WHL=%~dp0python3.7.4 requests2.22.0"
if not defined WHL if exist "%CD%\python3.7.4 requests2.22.0\requests-2.22.0-py2.py3-none-any.whl" set "WHL=%CD%\python3.7.4 requests2.22.0"
rem 在脚本所在目录（含子目录）里递归查找 whl，目录名被改过也能找到
if not defined WHL (
  for /f "delims=" %%f in ('dir /b /s /a-d "%~dp0requests-2.25.1-py2.py3-none-any.whl" 2^>nul') do (
    if not defined WHL for %%x in ("%%~dpf.") do set "WHL=%%~fx"
  )
)
if not defined WHL (
  for /f "delims=" %%f in ('dir /b /s /a-d "%~dp0requests-2.22.0-py2.py3-none-any.whl" 2^>nul') do (
    if not defined WHL for %%x in ("%%~dpf.") do set "WHL=%%~fx"
  )
)
if defined WHL (
  echo 使用 requests 离线包目录: %WHL%
) else (
  echo 本机没找到 requests 离线包目录，requests 将走联网安装。
)
echo.

rem ---------- 3. 判断权限：没有管理员权限就装到当前用户目录 ----------
rem 依次用 fltmc / fsutil / net session 三种方式探测，避免某台电脑停用了
rem Server 服务时 net session 报错、把管理员误判成普通用户
set "USER_OPT="
set "IS_ADMIN=0"
fltmc >nul 2>&1
if not errorlevel 1 set "IS_ADMIN=1"
if "%IS_ADMIN%"=="0" (
  fsutil dirty query %SystemDrive% >nul 2>&1
  if not errorlevel 1 set "IS_ADMIN=1"
)
if "%IS_ADMIN%"=="0" (
  net session >nul 2>&1
  if not errorlevel 1 set "IS_ADMIN=1"
)
if "%IS_ADMIN%"=="1" (
  echo 当前已获得管理员权限，将安装到各 Python 的安装目录（本机所有用户可用）。
  echo 提示：若 UAC 弹窗里输入的是另一个管理员账户，请确认上面列出的 Python 都是这台电脑要用的。
) else (
  set "USER_OPT=--user"
  echo 当前没有管理员权限，将逐个安装到对应用户的用户目录 ^(--user^)。
)
echo.

rem ---------- 4. 逐个安装 ----------
set "OKLIST=%TEMP%\pywinauto_ok_%RANDOM%.txt"
set "FAILLIST=%TEMP%\pywinauto_fail_%RANDOM%.txt"
type nul > "%OKLIST%"
type nul > "%FAILLIST%"

for /f "usebackq delims=" %%p in ("%LIST%") do call :install_one "%%p"

rem ---------- 5. 汇总 ----------
set /a N_OK=0
set /a N_FAIL=0
for /f "usebackq delims=" %%p in ("%OKLIST%") do set /a N_OK+=1
for /f "usebackq delims=" %%p in ("%FAILLIST%") do set /a N_FAIL+=1
echo.
echo ==================================================
echo  处理完毕：成功 %N_OK% 个，失败 %N_FAIL% 个
if "%IS_ADMIN%"=="1" echo  安装范围: 本机所有用户
if not "%IS_ADMIN%"=="1" echo  安装范围: 仅当前用户
echo  -------- 安装成功 --------
for /f "usebackq delims=" %%p in ("%OKLIST%") do echo   %%p
echo  -------- 安装失败 --------
for /f "usebackq delims=" %%p in ("%FAILLIST%") do echo   %%p
echo ==================================================
set "RC=0"
if not "%N_FAIL%"=="0" set "RC=1"
del "%LIST%" "%OKLIST%" "%FAILLIST%" >nul 2>&1
goto :end

:fail
echo.
echo ==================================================
echo  安装失败，请把上面的报错信息复制出来查看
echo ==================================================
if exist "%LIST%" del "%LIST%" >nul 2>&1
set "RC=1"

:end
echo.
pause
endlocal & exit /b %RC%

rem ==================== 子程序 ====================

rem 根据 py -0 输出的版本标记（如 -V:3.14）查出对应 python.exe 并加入列表
:add_by_tag
set "TAG=%~1"
set "TAG=%TAG:-V:=%"
if not defined TAG exit /b 0
for /f "delims=" %%p in ('py -%TAG% -c "import sys;print(sys.executable)" 2^>nul') do call :add_target "%%p"
exit /b 0

rem 把一个候选 python.exe 加入待安装列表（过滤无效路径和重复项）
:add_target
set "CAND=%~1"
if not defined CAND exit /b 0
if not exist "%CAND%" exit /b 0
for %%f in ("%CAND%") do set "CAND=%%~f"
rem 排除应用商店占位程序、沙箱/临时目录里的内置运行时，这些不是用户自装的 Python
echo(%CAND%| findstr /i /c:"\WindowsApps" /c:"\sandbox_runtime" /c:"\Temp" >nul
if not errorlevel 1 exit /b 0
rem 确认能真正运行（过滤损坏路径）
"%CAND%" -c "import sys" >nul 2>&1
if errorlevel 1 exit /b 0
findstr /i /x /c:"%CAND%" "%LIST%" >nul 2>&1
if not errorlevel 1 exit /b 0
>>"%LIST%" echo(%CAND%
exit /b 0

rem 对单个 Python 执行完整安装流程
:install_one
setlocal
set "P=%~1"
echo.
echo ==================================================
echo  Python: %P%
echo ==================================================
"%P%" -c "import sys; print('  版本: ' + sys.version.split(' ')[0])"

rem pip 检查
"%P%" -m pip --version >nul 2>&1
if errorlevel 1 (
  echo   该 Python 没有 pip，尝试自动补装 ...
  "%P%" -m ensurepip >nul 2>&1
  "%P%" -m pip --version >nul 2>&1 || "%P%" -m ensurepip --upgrade
  "%P%" -m pip --version >nul 2>&1
  if errorlevel 1 (
    echo   [失败] 这个 Python 没有 pip，跳过。
    >>"%FAILLIST%" echo(%P%
    endlocal
    exit /b 1
  )
)

rem [1/4] 离线安装 requests
echo   [1/4] 离线安装 requests（不联网）...
if defined WHL (
  "%P%" -m pip install --no-index --find-links="%WHL%" %USER_OPT% requests
  if errorlevel 1 echo   [提示] 离线包安装失败，稍后改用联网安装 requests。
) else (
  echo   跳过：没找到 requests 离线包目录。
)

rem [2/4] 装依赖
echo   [2/4] 安装依赖: six comtypes pywin32 requests ...
set "OLD=0"
"%P%" -c "import sys; sys.exit(0 if sys.version_info < (3,7) else 1)" >nul 2>&1
if not errorlevel 1 set "OLD=1"
if "%OLD%"=="1" (
  echo   检测到 Python 3.6 及以下，按 pywinauto 0.6.9 自带的要求固定依赖版本 ...
  set "DEPS=%USER_OPT% six requests setuptools "comtypes<=1.2.1" "pywin32<=227""
) else (
  set "DEPS=%USER_OPT% six requests setuptools comtypes pywin32"
)
set "ARGS=%DEPS%"
call :pip_try "%P%"
if errorlevel 1 goto :one_fail
echo   依赖安装完成。

rem [3/4] 装 pywinauto
echo   [3/4] 安装 pywinauto 0.6.9 ...
if defined PKG (
  set "ARGS=%USER_OPT% --no-deps "%PKG%""
) else (
  set "ARGS=%USER_OPT% --no-deps pywinauto==0.6.9"
)
call :pip_try "%P%"
if errorlevel 1 goto :one_fail

rem [4/4] 验证
echo   [4/4] 验证能否正常导入 ...
"%P%" -c "import pywinauto, requests, six, win32api, comtypes; print('  pywinauto ' + pywinauto.__version__ + ' | requests ' + requests.__version__ + ' | six/comtypes/pywin32 OK')"
if errorlevel 1 goto :one_fail
echo   [成功] %P%
>>"%OKLIST%" echo(%P%
endlocal
exit /b 0

:one_fail
echo   [失败] 这个 Python 安装未完成，继续处理下一个。
>>"%FAILLIST%" echo(%P%
endlocal
exit /b 1

:pip_try
set "TARGET=%~1"
rem 用 %ARGS% 依次尝试各个源：华为云 -> 清华 -> pip 默认源
"%TARGET%" -m pip install %ARGS% -i %M1% --trusted-host %H1%
if not errorlevel 1 exit /b 0
echo.
echo   华为云源失败，换清华源重试 ...
"%TARGET%" -m pip install %ARGS% -i %M2% --trusted-host %H2%
if not errorlevel 1 exit /b 0
echo.
echo   清华源也失败，改用 pip 默认源重试 ...
"%TARGET%" -m pip install %ARGS%
if not errorlevel 1 exit /b 0
exit /b 1

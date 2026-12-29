@echo off
setlocal EnableExtensions
set "PYTHONNOUSERSITE="
title 一键安装 pywinauto 0.6.9 及依赖（兼容新旧版 Python）

rem ==================== 可修改的配置 ====================
rem 1) 想装到哪个 Python，就填对应 python.exe 的完整路径；
rem    留空或该路径在本机不存在时，会自动查找本机的 Python
rem    （支持 Python 2.7 / 3.x，老版本 3.4~3.6 也能用）
set "PY=C:\Program Files\Python312\python.exe"

rem 2) pywinauto 0.6.9 源码包位置（tar.gz 或解压后的文件夹都可以）；
rem    留空或找不到时，会自动在 脚本所在目录 / 各磁盘根目录 查找，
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

rem ---------- 1. 找 Python ----------
if defined PY if not exist "%PY%" set "PY="
if not defined PY for /f "delims=" %%i in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
if not defined PY for /f "delims=" %%i in ('py -2 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
if not defined PY (
  for /f "delims=" %%i in ('where python 2^>nul') do (
    if not defined PY "%%i" -c "import sys" >nul 2>&1 && set "PY=%%i"
  )
)
rem 老版本 Python 可能没装 py 启动器、也不在 PATH 里，再找几个常见安装位置
if not defined PY (
  for %%d in ("C:\Python27" "C:\Python34" "C:\Python35" "C:\Python36" "C:\Python37" "C:\Python38" "C:\Python39" "C:\Python310" "C:\Python311" "C:\Python312" "C:\Program Files\Python*" "C:\Program Files (x86)\Python*" "%LOCALAPPDATA%\Programs\Python\Python*" "C:\Users\%USERNAME%\miniconda3" "C:\ProgramData\miniconda3") do (
    if not defined PY if exist "%%~d\python.exe" set "PY=%%~d\python.exe"
  )
)
if not defined PY (
  echo [错误] 没找到 Python，请把本文件开头的 PY 改成 python.exe 的完整路径。
  goto :fail
)
echo 使用的 Python: %PY%
"%PY%" --version
"%PY%" -m pip --version >nul 2>&1
if errorlevel 1 (
  echo   该 Python 没有 pip，尝试自动补装 ...
  "%PY%" -m ensurepip >nul 2>&1
  "%PY%" -m pip --version >nul 2>&1 || "%PY%" -m ensurepip --upgrade
  "%PY%" -m pip --version >nul 2>&1
  if errorlevel 1 (
    echo [错误] 这个 Python 没有 pip，请先安装 pip 或换一个 Python。
    goto :fail
  )
)
"%PY%" -c "import sys; print('Python 版本: ' + sys.version.split(' ')[0])"
echo.

rem ---------- 2. 找 pywinauto 源码包 ----------
if defined PKG if not exist "%PKG%" set "PKG="
if not defined PKG if exist "%~dp0pywinauto-0.6.9.tar.gz" set "PKG=%~dp0pywinauto-0.6.9.tar.gz"
if not defined PKG if exist "%~dp0pywinauto-0.6.9\pywinauto-0.6.9\setup.py" set "PKG=%~dp0pywinauto-0.6.9\pywinauto-0.6.9"
if not defined PKG if exist "%CD%\pywinauto-0.6.9.tar.gz" set "PKG=%CD%\pywinauto-0.6.9.tar.gz"
if not defined PKG if exist "%CD%\pywinauto-0.6.9\pywinauto-0.6.9\setup.py" set "PKG=%CD%\pywinauto-0.6.9\pywinauto-0.6.9"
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
if defined WHL (
  echo 使用 requests 离线包目录: %WHL%
) else (
  echo 本机没找到 requests 离线包目录，requests 将走联网安装。
)
echo.

rem ---------- 3. 判断权限：没有管理员权限就装到当前用户目录 ----------
set "USER_OPT="
net session >nul 2>&1
if errorlevel 1 (
  set "USER_OPT=--user"
  echo 当前没有管理员权限，将安装到当前用户目录 ^(--user^)。
  echo.
)

rem ---------- 3.5. 用本地离线包安装 requests ----------
echo [1/4] 离线安装 requests（不联网）...
if defined WHL (
  call :pip_offline
  if errorlevel 1 echo   [提示] 离线包安装失败，稍后改用联网安装 requests。
) else (
  echo   跳过：没找到 requests 离线包目录。
)
echo.

rem ---------- 4. 装依赖 ----------
echo [2/4] 安装依赖: six comtypes pywin32 requests ...

set "OLD=0"
"%PY%" -c "import sys; sys.exit(0 if sys.version_info < (3,7) else 1)" >nul 2>&1
if not errorlevel 1 set "OLD=1"
if "%OLD%"=="1" (
  echo   检测到 Python 3.6 及以下，按 pywinauto 0.6.9 自带的要求固定依赖版本 ...
  set DEPS=%USER_OPT% six requests setuptools "comtypes<=1.2.1" "pywin32<=227"
) else (
  set DEPS=%USER_OPT% six requests setuptools comtypes pywin32
)
set ARGS=%DEPS%
call :pip_try
if errorlevel 1 goto :fail
echo   依赖安装完成。
echo.

rem ---------- 5. 装 pywinauto ----------
echo [3/4] 安装 pywinauto 0.6.9 ...
if defined PKG (
  set ARGS=%USER_OPT% --no-deps "%PKG%"
) else (
  set ARGS=%USER_OPT% --no-deps pywinauto==0.6.9
)
call :pip_try
if errorlevel 1 goto :fail
echo.

rem ---------- 6. 验证 ----------
echo [4/4] 验证能否正常导入 ...
"%PY%" -c "import pywinauto, requests, six, win32api, comtypes; print('  pywinauto ' + pywinauto.__version__ + ' | requests ' + requests.__version__ + ' | six/comtypes/pywin32 OK')"
if errorlevel 1 goto :fail
echo.
echo ==================================================
echo  全部安装成功，可以正常运行脚本了
echo ==================================================
goto :end

:fail
echo.
echo ==================================================
echo  安装失败，请把上面的报错信息复制出来查看
echo ==================================================

:end
echo.
pause
endlocal
exit /b

:pip_offline
rem 只用本地 whl 包安装 requests，不访问网络；已装更高版本时 pip 会自动跳过
if not defined WHL exit /b 1
"%PY%" -m pip install --no-index --find-links="%WHL%" %USER_OPT% requests
if not errorlevel 1 exit /b 0
exit /b 1

:pip_try

rem 用 %ARGS% 依次尝试各个源：华为云 -> 清华 -> pip 默认源
"%PY%" -m pip install %ARGS% -i %M1% --trusted-host %H1%
if not errorlevel 1 exit /b 0
echo.
echo   华为云源失败，换清华源重试 ...
"%PY%" -m pip install %ARGS% -i %M2% --trusted-host %H2%
if not errorlevel 1 exit /b 0
echo.
echo   清华源也失败，改用 pip 默认源重试 ...
"%PY%" -m pip install %ARGS%
if not errorlevel 1 exit /b 0
exit /b 1
@echo off
setlocal
cd /d "%~dp0"
set "VsFind=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
for /f "usebackq delims=" %%V in (`"%VsFind%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VsRoot=%%V"
if not defined VsRoot (
  echo Install Desktop development with C++ and a Windows SDK in Visual Studio Installer.
  exit /b 1
)
call "%VsRoot%\Common7\Tools\VsDevCmd.bat" -arch=x64 -host_arch=x64
if errorlevel 1 exit /b 1
if not exist build mkdir build
if not exist dist mkdir dist
python -c "import sqlite3 as s, pathlib; p=pathlib.Path('build/seed.db'); p.unlink(missing_ok=True); d=s.connect(p); s.connect('file:hardware.db?mode=ro',uri=True).backup(d); d.execute('pragma journal_mode=delete'); assert d.execute('pragma integrity_check').fetchone()==('ok',); d.close()" || exit /b 1
rc /nologo /d COREBASE_RELEASE /fo build\release.res CoreBase.rc || exit /b 1
set "FLAGS=/nologo /std:c++17 /utf-8 /EHsc /O2 /MT /DUNICODE /D_UNICODE /DCOREBASE_RELEASE /I.vscode"
cl %FLAGS% /Fobuild\check.obj test_catalog.cpp /Febuild\check.exe /link build\release.res || exit /b 1
setlocal
set "LOCALAPPDATA=%CD%\build\test-%RANDOM%-%RANDOM%"
build\check.exe || exit /b 1
endlocal
cl %FLAGS% /Fobuild\release.obj "CPU&GPU.cpp" /Fedist\CoreBase.exe /link build\release.res /SUBSYSTEM:WINDOWS user32.lib gdi32.lib || exit /b 1

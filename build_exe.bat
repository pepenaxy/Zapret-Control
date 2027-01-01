@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo   Сборка ZapretControl.exe (PyInstaller, один файл)
echo ============================================================
echo.

python -c "import PyInstaller" >nul 2>&1
if errorlevel 1 (
    echo PyInstaller не найден - устанавливаю...
    python -m pip install --upgrade pyinstaller
    if errorlevel 1 (
        echo [ОШИБКА] Не удалось установить PyInstaller.
        pause
        exit /b 1
    )
)

echo Сборка ...
python -m PyInstaller --noconfirm --clean ^
    --onefile ^
    --noconsole ^
    --uac-admin ^
    --name ZapretControl ^
    --icon=app_icon.ico ^
    --add-data "app_icon.ico;." ^
    --add-data "assets;assets" ^
    ZapretControl.pyw

if errorlevel 1 (
    echo.
    echo [ОШИБКА] Сборка не удалась.
    pause
    exit /b 1
)

echo.
echo Готово: %~dp0dist\ZapretControl.exe

set "TARGET_EXE=D:\ZapretControl\ZapretControl.exe"
set "BUSY="
sc query zapret >nul 2>&1
if not errorlevel 1 (
    sc query zapret | find /I "RUNNING" >nul
    if not errorlevel 1 set "BUSY=1"
)
tasklist /FI "IMAGENAME eq ZapretControl.exe" /NH 2>nul | find /I "ZapretControl.exe" >nul
if not errorlevel 1 set "BUSY=1"

if defined BUSY (
    echo [ИНФО] Служба zapret или ZapretControl.exe запущены - копирование в D:\ZapretControl пропущено.
) else (
    if not exist "D:\ZapretControl" mkdir "D:\ZapretControl"
    copy /Y "dist\ZapretControl.exe" "%TARGET_EXE%" >nul
    if errorlevel 1 (
        echo [ПРЕДУПРЕЖДЕНИЕ] Не удалось скопировать ZapretControl.exe в %TARGET_EXE%.
    ) else (
        echo [OK] ZapretControl.exe скопирован в %TARGET_EXE%.
    )
)

echo Скопируйте .exe в папку с движком zapret (bin, lists, lua, utils, service.bat)
echo или запустите его в пустой папке - движок скачается с GitHub при первом запуске.
echo.
pause

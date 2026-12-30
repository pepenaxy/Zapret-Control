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
    ZapretControl.pyw

if errorlevel 1 (
    echo.
    echo [ОШИБКА] Сборка не удалась.
    pause
    exit /b 1
)

echo.
echo Готово: %~dp0dist\ZapretControl.exe
echo Скопируйте .exe в папку с движком zapret (bin, lists, lua, utils, service.bat)
echo или запустите его в пустой папке - движок скачается с GitHub при первом запуске.
echo.
pause

# -*- coding: utf-8 -*-
"""Apex — точка входа (графическая оболочка для службы zapret).

Работает как из исходников (pythonw ZapretControl.pyw), так и из собранного Apex.exe (PyInstaller).
Запрашивает права администратора (UAC), задаёт AppUserModelID (иконка в панели задач)
и запускает интерфейс. С флагом --minimized стартует сразу в системном трее,
с флагом --autostart через 3 секунды запускает Автонастройку и службу zapret.
"""

import ctypes
import os
import sys

# САМАЯ ПЕРВАЯ выполняемая строка: AppUserModelID задаётся до импорта PySide6
# и до создания QApplication, чтобы Windows группировала окно с ярлыком
# "Apex" и брала иконку из него, а не из pythonw.exe.
try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("hussein.apex.v1")
except Exception:  # noqa: BLE001
    pass

FROZEN = bool(getattr(sys, "frozen", False))
APP_DIR = os.path.dirname(os.path.abspath(__file__))


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


def elevate() -> bool:
    """Перезапустить себя с правами администратора (запрос UAC)."""
    flags = []
    if "--minimized" in sys.argv:
        flags.append("--minimized")
    if "--autostart" in sys.argv:
        flags.append("--autostart")
    suffix = " ".join(flags)
    try:
        if FROZEN:
            exe = sys.executable
            params = suffix
            workdir = os.path.dirname(exe)
        else:
            exe = sys.executable
            params = f'"{os.path.abspath(__file__)}"' + (f" {suffix}" if suffix else "")
            workdir = APP_DIR
        result = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, workdir, 1)
        return int(result) > 32
    except Exception:  # noqa: BLE001
        return False


def main() -> int:
    if not is_admin():
        elevate()
        return 0

    if not FROZEN and APP_DIR not in sys.path:
        sys.path.insert(0, APP_DIR)

    start_minimized = "--minimized" in sys.argv
    start_autostart = "--autostart" in sys.argv

    import config

    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    import logger as logger_mod
    import visuals
    from main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setOrganizationName("MultiTool")
    app.setQuitOnLastWindowClosed(False)  # окно прячется в трей, а не закрывает программу

    if os.path.isfile(config.ICON_PATH):
        app.setWindowIcon(QIcon(config.ICON_PATH))

    settings = visuals.load_settings()
    visuals.apply_app_theme(
        app,
        settings["theme"],
        settings.get("accent", ""),
        visuals.effective_text_color(settings),
        settings.get("font", visuals.DEFAULT_FONT),
        settings.get("font_size", visuals.DEFAULT_FONT_SIZE),
    )

    if FROZEN and config.requires_installer():
        from installer_dialog import InstallerDialog

        logger_mod.log_event("Запуск окна установщика Apex", "info")
        dialog = InstallerDialog(settings)
        dialog.exec()
        return 0

    window = MainWindow(start_minimized=start_minimized, start_autostart=start_autostart)
    window.center_on_screen()
    logger_mod.log_event(
        "Приложение запущено"
        + (" (в трее, --minimized)" if start_minimized else "")
        + (" (автозапуск Windows, --autostart)" if start_autostart else "")
        + (" [exe]" if FROZEN else ""),
        "info",
    )
    if start_minimized:
        window.start_in_tray()
    else:
        window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

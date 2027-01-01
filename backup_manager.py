# -*- coding: utf-8 -*-
"""Экспорт и восстановление пользовательских данных Zapret Control в ZIP.

В архив попадают:
  * lists\\*.txt                 — пользовательские списки доменов;
  * config.json                 — настройки интерфейса и автозапуска;
  * tools\\tglock.secret        — секрет локального Telegram-прокси.
"""

import os
import time
import zipfile

import config

ALLOWED_LIST_DIR = "lists/"
CONFIG_ENTRY = "config.json"
SECRET_ENTRY = "tools/tglock.secret"


def suggested_backup_name() -> str:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    return f"ZapretControl-backup-{stamp}.zip"


def _list_files() -> list:
    directory = config.LISTS_DIR
    if not os.path.isdir(directory):
        return []
    try:
        names = sorted(
            name for name in os.listdir(directory)
            if name.lower().endswith(".txt") and os.path.isfile(os.path.join(directory, name))
        )
    except OSError:
        return []
    return names


def export_backup(zip_path: str) -> dict:
    """Сохранить пользовательские данные в ZIP. Возвращает сводку."""
    if not zip_path:
        raise ValueError("Не указан путь для сохранения архива")
    parent = os.path.dirname(os.path.abspath(zip_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    lists = _list_files()
    saved = []
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in lists:
            path = os.path.join(config.LISTS_DIR, name)
            try:
                zf.write(path, ALLOWED_LIST_DIR + name)
                saved.append("lists/" + name)
            except OSError:
                continue
        if os.path.isfile(config.CONFIG_JSON):
            zf.write(config.CONFIG_JSON, CONFIG_ENTRY)
            saved.append(CONFIG_ENTRY)
        if os.path.isfile(config.TGLOCK_SECRET):
            zf.write(config.TGLOCK_SECRET, SECRET_ENTRY)
            saved.append(SECRET_ENTRY)

    if not saved:
        try:
            os.remove(zip_path)
        except OSError:
            pass
        raise RuntimeError("Нет данных для резервной копии (списки, config.json и секрет не найдены)")

    return {
        "path": zip_path,
        "files": saved,
        "lists": len(lists),
        "has_config": CONFIG_ENTRY in saved,
        "has_secret": SECRET_ENTRY in saved,
    }


def import_backup(zip_path: str) -> dict:
    """Восстановить данные из ZIP. Неизвестные и небезопасные пути пропускаются."""
    if not zip_path or not os.path.isfile(zip_path):
        raise FileNotFoundError("Файл архива не найден")

    restored = []
    skipped = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            # Защита от path traversal: используем только безопасные basename.
            parts = [p for p in name.split("/") if p not in ("", ".")]
            if any(p == ".." for p in parts):
                skipped.append(name)
                continue

            target = None
            if len(parts) == 2 and parts[0] == "lists" and parts[1].lower().endswith(".txt"):
                os.makedirs(config.LISTS_DIR, exist_ok=True)
                target = os.path.join(config.LISTS_DIR, os.path.basename(parts[1]))
                rel = "lists/" + os.path.basename(parts[1])
            elif len(parts) == 1 and parts[0] == CONFIG_ENTRY:
                os.makedirs(os.path.dirname(config.CONFIG_JSON), exist_ok=True)
                target = config.CONFIG_JSON
                rel = CONFIG_ENTRY
            elif len(parts) == 2 and parts[0] == "tools" and parts[1] == "tglock.secret":
                os.makedirs(os.path.dirname(config.TGLOCK_SECRET), exist_ok=True)
                target = config.TGLOCK_SECRET
                rel = SECRET_ENTRY
            else:
                skipped.append(name)
                continue

            data = zf.read(info)
            tmp = target + ".restore.tmp"
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, target)
            restored.append(rel)

    if not restored:
        raise RuntimeError("В архиве не найдено подходящих файлов для восстановления")

    return {
        "path": zip_path,
        "files": restored,
        "lists": sum(1 for item in restored if item.startswith("lists/")),
        "has_config": CONFIG_ENTRY in restored,
        "has_secret": SECRET_ENTRY in restored,
        "skipped": skipped,
    }
